from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import SimpleRouter

import apps.finance.views as billing
import apps.inventory.operations_views as stock
import apps.people.views as people
import apps.work.views as work
from apps.accounts import sessions
from apps.accounts import views as auth
from apps.catalog import extras
from apps.common import masters, order_views
from apps.finance import controls, crm
from apps.finance.supplier_returns import SupplierReturns
from apps.inventory.views import BalanceViewSet, MovementViewSet
from apps.organizations import access
from apps.purchasing import offers
from apps.reporting.views import Reports

router = SimpleRouter(use_regex_path=False)
router.register("accounts", controls.Accounts, basename="accounts")
router.register("manual-entries", controls.Entries, basename="manual-entries")
router.register("advances", controls.Advances, basename="advances")
router.register("budgets", controls.Budgets, basename="budgets")
router.register("recurring-expenses", controls.Schedules, basename="recurring-expenses")
router.register("rfqs", offers.Requests, basename="rfqs")
router.register("offers", offers.Offers, basename="offers")
router.register("prices", extras.Prices, basename="prices")
router.register("photos", extras.Photos, basename="photos")
router.register("reports", Reports, basename="reports")
router.register("policies", access.Policies, basename="policies")
router.register("members", access.Members, basename="members")
router.register("invitations", access.Invitations, basename="invitations")
router.register("audit-events", access.Events, basename="audit-events")
router.register("branches", masters.BranchViewSet)
router.register("units", masters.UnitViewSet)
router.register("products", masters.ProductViewSet)
router.register("variants", masters.VariantViewSet)
router.register("warehouses", masters.WarehouseViewSet)
router.register("customers", masters.CustomerViewSet)
router.register("suppliers", masters.SupplierViewSet)
router.register("purchase-orders", order_views.PurchaseViewSet)
router.register("sales-orders", order_views.SalesViewSet)
router.register("receipts", order_views.ReceiptViewSet)
router.register("shipments", order_views.ShipmentViewSet)
router.register("inventory/balances", BalanceViewSet)
router.register("inventory/movements", MovementViewSet)

router.register("invoices", billing.InvoiceView, basename="invoices")
router.register("supplier-bills", billing.BillView, basename="supplier-bills")
router.register("refunds", billing.RefundView, basename="refunds")
router.register("payments", billing.PaymentView, basename="payments")
router.register("credit-notes", billing.CreditView, basename="credit-notes")
router.register("journals", billing.JournalView, basename="journals")

router.register("lots", stock.LotView, basename="lots")
router.register("picks", stock.PickView, basename="picks")
router.register("transfers", stock.TransferView, basename="transfers")
router.register("returns", stock.ReturnView, basename="returns")
router.register("counts", stock.CountView, basename="counts")

router.register("leads", crm.LeadView, basename="leads")
router.register("quotes", crm.QuoteView, basename="quotes")
router.register("expenses", crm.ExpenseView, basename="expenses")

router.register("employees", people.EmployeeView, basename="employees")
router.register("attendance", people.AttendanceView, basename="attendance")
router.register("holidays", people.Holidays, basename="holidays")
router.register("leave", people.LeaveView, basename="leave")
router.register("payslips", people.PayslipView, basename="payslips")

router.register("project-clients", work.ProjectClients, basename="project-clients")
router.register("debit-notes", SupplierReturns, basename="debit-notes")
router.register("projects", work.ProjectView, basename="projects")
router.register("milestones", work.Milestones, basename="milestones")
router.register("tasks", work.TaskView, basename="tasks")
router.register("time-entries", work.TimeView, basename="time-entries")
router.register("ticket-messages", work.Messages, basename="ticket-messages")
router.register("tickets", work.TicketView, basename="tickets")
router.register("documents", work.AttachmentView, basename="documents")
router.register("preferences", work.Preferences, basename="preferences")
router.register("notifications", work.NotificationView, basename="notifications")

urlpatterns = [
    path("auth/sessions/", sessions.Sessions.as_view()),
    path("auth/sessions/<int:pk>/revoke/", sessions.Revoke.as_view()),
    path("auth/reset/", sessions.Reset.as_view()),
    path("auth/password/", sessions.Password.as_view()),
    path("auth/accept/", access.Accept.as_view()),
    path("auth/csrf/", auth.Csrf.as_view()),
    path("auth/login/", auth.Login.as_view()),
    path("auth/refresh/", auth.Refresh.as_view()),
    path("auth/logout/", auth.Logout.as_view()),
    path("auth/me/", auth.Me.as_view()),
    path("companies/<int:company_id>/", include(router.urls)),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema")),
]
