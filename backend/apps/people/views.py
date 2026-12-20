from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers as s
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied

from apps.common.commands import CommandViewSet, command, require
from apps.organizations.models import Membership

from . import services
from .models import Attendance, Employee, Holiday, Leave, Payslip


class PeopleView(CommandViewSet):
    allowed_roles = write_roles = (
        "hr",
        "manager",
        "employee",
        "sales",
        "warehouse",
        "accountant",
    )
    employee_field = "employee__user"

    def privileged(self):
        return self.role == "hr" or self.membership.hr_access

    def check_permissions(self, request):
        super().check_permissions(request)
        if request.method == "POST":
            if self.action in ("finalize", "pay"):
                if (
                    self.role not in ("accountant", "owner")
                    or not self.membership.hr_access
                ):
                    raise PermissionDenied("Explicit payroll approval access required.")
            elif not self.privileged() and not (
                self.action == "create" and self.queryset.model in (Leave, Attendance)
            ):
                raise PermissionDenied("HR access required.")

    def get_queryset(self):
        rows = super().get_queryset()
        if getattr(self, "swagger_fake_view", False) or self.privileged():
            return rows
        return rows.filter(**{self.employee_field: self.request.user})

    def employee(self, pk):
        rows = Employee.objects.select_for_update().filter(
            company_id=self.membership.company_id, active=True
        )
        if not self.privileged():
            rows = rows.filter(user=self.request.user)
        return get_object_or_404(rows, pk=pk)


class EmployeeInput(s.Serializer):
    department = s.CharField(required=False, max_length=100)
    designation = s.CharField(required=False, max_length=100)
    email = s.EmailField(required=False)
    name = s.CharField(max_length=150)
    staff_number = s.CharField(max_length=40)
    username = s.CharField(max_length=150, required=False, allow_blank=True)
    monthly_salary = s.DecimalField(max_digits=14, decimal_places=2, min_value=0)
    leave_days = s.IntegerField(min_value=0, max_value=366, default=12)


class EmployeeSerializer(s.ModelSerializer):
    class Meta:
        model = Employee
        fields = (
            "id",
            "name",
            "staff_number",
            "department",
            "designation",
            "email",
            "exited_at",
            "user",
            "monthly_salary",
            "leave_days",
            "active",
        )


class EmployeeView(PeopleView):
    employee_field = "user"
    queryset = Employee.objects.all()
    serializer_class = EmployeeSerializer
    search_fields = ("name", "staff_number")

    @command(EmployeeInput, True)
    def create(self, request, company_id):
        def apply(username=None, **data):
            user = (
                get_object_or_404(
                    Membership,
                    company_id=company_id,
                    user__username=username,
                    active=True,
                    user__is_active=True,
                ).user
                if username
                else None
            )
            return Employee.objects.create(company_id=company_id, user=user, **data)

        return self.run(EmployeeInput, apply)

    @command()
    @action(detail=True, methods=["post"])
    def exit(self, request, company_id, pk):
        def apply():
            row = self.employee(pk)
            if row.user_id:
                member = get_object_or_404(
                    Membership.objects.select_for_update(),
                    user_id=row.user_id,
                    company_id=company_id,
                )
                require(
                    member.role != "owner" and member.user_id != request.user.pk,
                    "Transfer ownership or use another reviewer before offboarding.",
                )
                member.active = False
                member.save(update_fields=["active"])
            row.active = False
            row.exited_at = timezone.now()
            row.save(update_fields=["active", "exited_at"])
            return row

        return self.run(None, apply)


class HolidayInput(s.Serializer):
    date = s.DateField()
    name = s.CharField(max_length=100)


class HolidayRow(s.ModelSerializer):
    class Meta:
        model = Holiday
        fields = ("id", "date", "name")


class Holidays(CommandViewSet):
    allowed_roles = PeopleView.allowed_roles
    write_roles = ("hr",)
    serializer_class = HolidayRow
    queryset = Holiday.objects.all()
    search_fields = ("name",)

    @command(HolidayInput, True)
    def create(self, request, company_id):
        def apply(date, name):
            from apps.organizations.models import Company

            Company.objects.select_for_update().get(pk=company_id)
            require(
                not Payslip.objects.filter(
                    company_id=company_id, month=date.replace(day=1)
                ).exists(),
                "Payroll already prepared.",
            )
            require(
                not Leave.objects.filter(
                    company_id=company_id,
                    start__lte=date,
                    end__gte=date,
                    status__in=["pending", "approved"],
                ).exists(),
                "Resolve existing leave before changing the calendar.",
            )
            return Holiday.objects.create(company_id=company_id, date=date, name=name)

        return self.run(HolidayInput, apply)


class Shift(s.Serializer):
    start = s.DateTimeField()
    end = s.DateTimeField()
    break_minutes = s.IntegerField(min_value=0, default=0, max_value=1440)


class Correction(Shift):
    reason = s.CharField(max_length=300)


class AttendanceInput(Shift):
    employee = s.IntegerField(min_value=1)


class AttendanceSerializer(s.ModelSerializer):
    name = s.CharField(source="employee.name")

    class Meta:
        model = Attendance
        fields = (
            "id",
            "employee",
            "name",
            "start",
            "end",
            "break_minutes",
            "original_start",
            "original_end",
            "original_break",
            "correction",
        )


class AttendanceView(PeopleView):
    queryset = Attendance.objects.select_related("employee")
    serializer_class = AttendanceSerializer
    search_fields = ("employee__name",)

    @command(Correction)
    @action(detail=True, methods=["post"])
    def correct(self, request, company_id, pk):
        def apply(**data):
            shift = self.get_object()
            employee = self.employee(shift.employee_id)
            require(
                employee.user_id != request.user.id,
                "A different HR reviewer must correct this shift.",
            )
            return services.attendance(employee, shift=self.get_object(), **data)

        return self.run(Correction, apply)

    @command(AttendanceInput, True)
    def create(self, request, company_id):
        return self.run(
            AttendanceInput,
            lambda employee, **data: services.attendance(
                self.employee(employee), **data
            ),
        )


class LeaveInput(s.Serializer):
    half_day = s.BooleanField(default=False)
    afternoon = s.BooleanField(default=False)
    employee = s.IntegerField(min_value=1)
    start = s.DateField()
    end = s.DateField()
    paid = s.BooleanField()


class LeaveSerializer(s.ModelSerializer):
    name = s.CharField(source="employee.name")

    class Meta:
        model = Leave
        fields = (
            "id",
            "employee",
            "name",
            "start",
            "end",
            "paid",
            "half_day",
            "afternoon",
            "status",
            "reviewer",
        )


class LeaveView(PeopleView):
    queryset = Leave.objects.select_related("employee")
    serializer_class = LeaveSerializer
    search_fields = ("employee__name", "status")

    @command(LeaveInput, True)
    def create(self, request, company_id):
        return self.run(
            LeaveInput,
            lambda employee, **data: services.request_leave(
                self.employee(employee), **data
            ),
        )

    @command()
    @action(detail=True, methods=["post"])
    def approve(self, request, company_id, pk):
        return self.run(
            None,
            lambda: services.review_leave(company_id, pk, request.user, self.action),
        )

    @command()
    @action(detail=True, methods=["post"])
    def reject(self, request, company_id, pk):
        return self.run(
            None,
            lambda: services.review_leave(company_id, pk, request.user, self.action),
        )

    @command()
    @action(detail=True, methods=["post"])
    def cancel(self, request, company_id, pk):
        return self.run(
            None,
            lambda: services.review_leave(company_id, pk, request.user, self.action),
        )


class PayrollInput(s.Serializer):
    allowance = s.DecimalField(max_digits=14, decimal_places=2, min_value=0, default=0)
    deduction = s.DecimalField(max_digits=14, decimal_places=2, min_value=0, default=0)
    adjustment_reason = s.CharField(required=False, max_length=300, default="")
    employee = s.IntegerField(min_value=1)
    month = s.DateField()


class PayslipSerializer(s.ModelSerializer):
    name = s.CharField(source="employee.name")

    class Meta:
        model = Payslip
        fields = (
            "id",
            "employee",
            "name",
            "month",
            "gross",
            "allowance",
            "deduction",
            "adjustment_reason",
            "payable_days",
            "paid_leave",
            "unpaid_leave",
            "worked_minutes",
            "net",
            "withholding",
            "withholding_rate",
            "withholding_label",
            "status",
        )


class PayslipView(PeopleView):
    queryset = Payslip.objects.select_related("employee")
    serializer_class = PayslipSerializer
    search_fields = ("employee__name", "status")

    @command(PayrollInput, True)
    def create(self, request, company_id):
        return self.run(
            PayrollInput,
            lambda employee, month, **data: services.prepare(
                self.employee(employee), request.user, month, **data
            ),
        )

    @command()
    @action(detail=True, methods=["post"])
    def finalize(self, request, company_id, pk):
        return self.run(
            None, lambda: services.settle(company_id, pk, request.user, self.action)
        )

    @command()
    @action(detail=True, methods=["post"])
    def pay(self, request, company_id, pk):
        return self.run(
            None, lambda: services.settle(company_id, pk, request.user, self.action)
        )
