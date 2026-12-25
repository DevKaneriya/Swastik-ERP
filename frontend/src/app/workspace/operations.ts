import type { Company, Role } from '../core/api';

export type Row = { id: number; [key: string]: unknown };
export type Field = {
  key: string;
  label: string;
  type?: string;
  source?: string;
  optional?: boolean;
};
export type Screen = {
  path: string;
  title: string;
  group: string;
  columns: string[];
  fields?: Field[];
  roles?: Role[];
  createRoles?: Role[];
  operation: true;
};
const finance: Role[] = ['owner', 'accountant'];
const stock: Role[] = ['owner', 'warehouse', 'accountant'];
const handling: Role[] = ['owner', 'warehouse'];
const sales: Role[] = ['owner', 'sales'];
const field = (key: string, label: string, type = 'text', optional = false): Field => ({
  key,
  label,
  type,
  optional,
});
const link = (key: string, label: string, source: string, optional = false): Field => ({
  key,
  label,
  source,
  optional,
});
const amount = field('amount', 'Amount (INR)', 'money');
const employee = link('employee', 'Employee', 'employees');
const project = link('project', 'Project', 'projects');
const lot = link('lot', 'Batch and location', 'lots');
const qty = field('quantity', 'Units', 'number');
const reason = field('reason', 'Reason');
const date = (key: string, label: string) => field(key, label, 'date');
const screen = (
  group: string,
  path: string,
  title: string,
  columns: string,
  fields?: Field[],
  roles?: Role[],
  createRoles?: Role[],
): Screen => ({
  group,
  path,
  title,
  columns: columns.split(' '),
  fields,
  roles,
  createRoles,
  operation: true,
});
const invoiceFields = (source: string) => [
  link('order', 'Order', source),
  date('due_date', 'Due date'),
  field('discount_rate', 'Discount %', 'text', true),
  field('tax_label', 'Tax component', 'text', true),
  field('tax_rate', 'Tax %', 'text', true),
];
const invoiceColumns =
  'number party due_date discount tax_label tax total debited outstanding status lines';
const grant = [
  field('role', 'Company role', 'role'),
  link('branch', 'Restrict sales or warehouse to branch', 'branches', true),
];
const category = field('category', 'Category');
const month = field('month', 'Month', 'month');
export const screens: Screen[] = [
  screen(
    'Administration',
    'policies',
    'Company settings',
    'effective address registration invoice_footer tax_label tax_rate withholding_label withholding_rate',
    [
      date('effective', 'Effective from'),
      field('address', 'Company address'),
      field('registration', 'Tax registration', 'text', true),
      field('invoice_footer', 'Invoice footer', 'text', true),
      field('tax_label', 'Sales tax name', 'text', true),
      field('tax_rate', 'Default sales tax %', 'text', true),
      field('withholding_label', 'Payroll withholding name', 'text', true),
      field('withholding_rate', 'Payroll withholding %', 'text', true),
    ],
    ['owner', 'accountant', 'hr'],
    ['owner'],
  ),
  screen(
    'Work',
    'milestones',
    'Milestones',
    'id project name due progress',
    [project, field('name', 'Milestone'), date('due', 'Due date')],
    undefined,
    ['owner', 'manager'],
  ),
  screen(
    'Purchasing',
    'rfqs',
    'Quote requests',
    'id sku warehouse quantity deadline comparison order',
    [
      link('variant', 'SKU', 'variants'),
      link('warehouse', 'Warehouse', 'warehouses'),
      qty,
      date('deadline', 'Offer deadline'),
    ],
    finance,
    ['owner'],
  ),
  screen(
    'Purchasing',
    'offers',
    'Supplier offers',
    'request sku party price lead_days chosen order',
    [
      link('request', 'Request', 'rfqs'),
      link('supplier', 'Supplier', 'suppliers'),
      field('price', 'Unit price', 'money'),
      field('lead_days', 'Lead days', 'number'),
    ],
    finance,
    ['owner'],
  ),
  screen(
    'Master data',
    'prices',
    'Price lists',
    'name sku effective amount',
    [
      link('variant', 'SKU', 'variants'),
      field('name', 'List name'),
      date('effective', 'Effective from'),
      amount,
    ],
    ['owner', 'accountant', 'sales'],
    ['owner'],
  ),
  screen(
    'Master data',
    'photos',
    'Product images',
    'product_name name',
    [link('product', 'Product', 'products'), field('content', 'PNG or JPEG', 'file')],
    ['owner', 'accountant', 'sales', 'warehouse'],
    ['owner'],
  ),
  screen(
    'Finance',
    'accounts',
    'Chart of accounts',
    'id name kind parent',
    [
      field('name', 'Name'),
      field('kind', 'Account type', 'account-kind'),
      link('parent', 'Parent', 'accounts', true),
    ],
    finance,
  ),
  screen(
    'Finance',
    'manual-entries',
    'Manual entries',
    'number source debit credit amount reason',
    [link('debit', 'Debit', 'accounts'), link('credit', 'Credit', 'accounts'), amount, reason],
    finance,
  ),
  screen(
    'Finance',
    'advances',
    'Customer advances',
    'number customer reference amount remaining reversed',
    [link('customer', 'Customer', 'customers'), amount, field('reference', 'Reference')],
    finance,
  ),
  screen(
    'Finance',
    'budgets',
    'Monthly budgets',
    'month category amount spent',
    [month, category, amount],
    finance,
  ),
  screen(
    'Finance',
    'recurring-expenses',
    'Recurring expenses',
    'description category amount next_month active',
    [month, category, field('description', 'Description'), amount],
    finance,
  ),
  screen(
    'Finance',
    'debit-notes',
    'Supplier returns',
    'number bill lot quantity amount reason',
    [lot, qty, reason],
    finance,
  ),
  screen(
    'Inventory',
    'lots',
    'Batches',
    'id batch sku warehouse receipt expires quantity held',
    undefined,
    stock,
  ),
  screen(
    'Inventory',
    'picks',
    'Dispatch trace',
    'id shipment sku batch receipt quantity returned',
    undefined,
    stock,
  ),
  screen(
    'Inventory',
    'transfers',
    'Transfers',
    'number batch source target quantity status',
    [lot, link('destination', 'Destination', 'warehouses'), qty],
    stock,
    handling,
  ),
  screen(
    'Inventory',
    'returns',
    'Returns',
    'number shipment batch receipt quantity quarantine reason',
    [
      link('pick', 'Dispatch and batch', 'picks'),
      qty,
      field('quarantine', 'Quarantine units', 'number'),
      reason,
    ],
    stock,
    handling,
  ),
  screen(
    'Inventory',
    'counts',
    'Stock counts',
    'id lot expected counted reason',
    [lot, field('counted', 'Counted units', 'number'), reason],
    stock,
    ['owner'],
  ),
  screen('Overview', 'journals/dashboard', 'Overview', '', undefined, finance),
  screen('Finance', 'invoices', 'Invoices', invoiceColumns, invoiceFields('sales-orders'), finance),
  screen(
    'Finance',
    'supplier-bills',
    'Supplier bills',
    invoiceColumns + ' supplier_reference',
    [
      ...invoiceFields('purchase-orders'),
      field('supplier_reference', 'Supplier reference', 'text', true),
      field('reviewed_total', 'Reviewed total (INR)', 'text', true),
    ],
    finance,
  ),
  screen(
    'Finance',
    'payments',
    'Payments',
    'number reference amount outgoing is_refund bank_reference cleared_on allocations reversed',
    [field('reference', 'Payment reference'), field('direction', 'Direction', 'direction'), amount],
    finance,
  ),
  screen(
    'Finance',
    'refunds',
    'Refunds',
    'number reference amount allocations reversed',
    [
      link('invoice', 'Invoice with credit', 'invoices'),
      amount,
      field('reference', 'Refund reference'),
    ],
    finance,
  ),
  screen(
    'Finance',
    'credit-notes',
    'Credit notes',
    'number invoice returned amount',
    [link('returned', 'Approved return', 'returns')],
    finance,
  ),
  screen(
    'Finance',
    'journals',
    'Journal',
    'number posting_date source debit credit amount reason',
    undefined,
    finance,
  ),
  screen(
    'Finance',
    'journals/aging',
    'Aging',
    'number party direction bucket amount',
    undefined,
    finance,
  ),
  screen(
    'Finance',
    'expenses',
    'Expenses',
    'number description category period amount project status',
    [
      field('description', 'Description'),
      field('category', 'Category', 'text', true),
      amount,
      { ...project, optional: true },
    ],
  ),
  screen(
    'Sales',
    'leads',
    'Leads',
    'id name address source owner stage follow_up notes customer',
    [
      field('name', 'Name'),
      field('address', 'Address', 'text', true),
      field('source', 'Source', 'text', true),
      field('follow_up', 'Follow-up', 'date', true),
    ],
    sales,
  ),
  screen(
    'Sales',
    'quotes',
    'Quotes',
    'number party expires approved order lines',
    [
      link('customer', 'Customer', 'customers'),
      link('warehouse', 'Warehouse', 'warehouses'),
      date('expires', 'Valid through'),
    ],
    sales,
  ),
  screen(
    'People',
    'employees',
    'Employees',
    'staff_number name department designation email monthly_salary leave_days active exited_at',
    [
      field('name', 'Full name'),
      field('staff_number', 'Staff number'),
      field('department', 'Department', 'text', true),
      field('designation', 'Designation', 'text', true),
      field('email', 'Email', 'text', true),
      field('username', 'Member username', 'text', true),
      field('monthly_salary', 'Monthly salary (INR)', 'money'),
      field('leave_days', 'Annual paid leave days', 'number'),
    ],
  ),
  screen(
    'People',
    'attendance',
    'Attendance',
    'name start end break_minutes original_start original_end correction',
    [
      employee,
      field('start', 'Clock in (IST)', 'datetime-local'),
      field('end', 'Clock out (IST)', 'datetime-local'),
      field('break_minutes', 'Break minutes', 'text', true),
    ],
  ),
  screen(
    'People',
    'holidays',
    'Holidays',
    'date name',
    [date('date', 'Holiday date'), field('name', 'Name')],
    undefined,
    ['owner', 'hr'],
  ),
  screen('People', 'leave', 'Leave', 'name start end paid half_day afternoon status', [
    employee,
    date('start', 'Start'),
    date('end', 'End'),
    field('paid', 'Leave type', 'paid'),
    field('half_day', 'Half day', 'flag'),
    field('afternoon', 'Afternoon (half days only)', 'flag'),
  ]),
  screen(
    'People',
    'payslips',
    'Payslips',
    'name month gross allowance deduction adjustment_reason paid_leave unpaid_leave worked_minutes payable_days withholding_label withholding_rate withholding net status',
    [
      employee,
      field('month', 'Salary month', 'month'),
      field('allowance', 'Allowance (INR)', 'text', true),
      field('deduction', 'Deduction (INR)', 'text', true),
      field('adjustment_reason', 'Adjustment reason', 'text', true),
    ],
  ),
  screen(
    'Work',
    'projects',
    'Projects',
    'id name manager client due progress budget cost',
    [
      field('name', 'Project name'),
      link('client', 'Client', 'project-clients', true),
      field('due', 'Due date', 'date', true),
      field('budget', 'Budget (INR)', 'money'),
      field('members', 'Member usernames, comma-separated', 'text', true),
    ],
    undefined,
    ['owner', 'manager'],
  ),
  screen(
    'Work',
    'tasks',
    'Tasks',
    'id title project milestone parent priority assignee due depends_on status comments',
    [
      project,
      field('title', 'Task'),
      link('target', 'Milestone', 'milestones', true),
      field('priority', 'Priority', 'priority'),
      link('parent', 'Parent task', 'tasks', true),
      field('assignee', 'Assignee username'),
      date('due', 'Due date'),
      link('depends_on', 'Depends on', 'tasks', true),
    ],
    undefined,
    ['owner', 'manager'],
  ),
  screen('Work', 'time-entries', 'Time entries', 'task user minutes approved', [
    link('task', 'Assigned task', 'tasks'),
    field('minutes', 'Minutes', 'number'),
  ]),
  screen(
    'Work',
    'tickets',
    'Support tickets',
    'id subject description opened_by assigned_to priority due status resolution',
    [
      field('subject', 'Subject'),
      field('description', 'Description'),
      field('assigned_to', 'Assign to username'),
      field('priority', 'Priority', 'priority'),
      field('due', 'Deadline', 'date', true),
    ],
  ),
  screen('Work', 'ticket-messages', 'Ticket messages', 'subject author text internal created_at', [
    link('ticket', 'Ticket', 'tickets'),
    field('text', 'Message'),
    field('internal', 'Internal note (assignee only)', 'flag'),
  ]),
  screen(
    'Work',
    'documents',
    'Documents',
    'id folder name version previous project ticket uploaded_at',
    [
      field('folder', 'Folder', 'text', true),
      link('previous', 'Previous version', 'documents', true),
      { ...project, optional: true },
      link('ticket', 'Ticket', 'tickets', true),
      field('content', 'PDF, PNG or TXT · 1 MiB maximum', 'file'),
    ],
  ),
  screen(
    'Administration',
    'members',
    'Members',
    'username role location hr_access active',
    undefined,
    ['owner'],
  ),
  screen(
    'Administration',
    'invitations',
    'Invitations',
    'username role branch expires used revoked',
    [field('username', 'Username'), ...grant],
    ['owner'],
  ),
  screen(
    'Administration',
    'audit-events',
    'Audit history',
    'created_at username action record fields reason request_id',
    undefined,
    ['owner'],
  ),
  screen(
    'Administration',
    'branches',
    'Branches',
    'name',
    [field('name', 'Branch name')],
    ['owner'],
  ),
  screen('Work', 'preferences', 'Reminder preferences', 'tasks tickets leads', [
    field('tasks', 'Task reminders', 'flag'),
    field('tickets', 'Ticket reminders', 'flag'),
    field('leads', 'Lead reminders', 'flag'),
  ]),
  screen('Work', 'notifications', 'Notifications', 'message created_at read'),
];

export function actionsFor(path: string, row: Row, c: Company, user: string): string[] {
  const status = row['status'],
    owner = c.role === 'owner',
    operate = handling.includes(c.role);
  switch (path) {
    case 'offers':
      return owner && !row['order'] ? ['select'] : [];
    case 'photos':
      return ['preview'];
    case 'members':
      return ['change'];
    case 'invitations':
      return row['used'] || row['revoked'] ? [] : ['revoke'];
    case 'invoices':
      if (Number(row['outstanding']) > 0) return ['pdf', 'reminder', 'collection', 'reverse'];
      return status === 'reversed' ? ['pdf'] : ['pdf', 'reverse'];
    case 'supplier-bills':
      return status === 'reversed' ? ['pdf'] : ['pdf', 'reverse'];
    case 'refunds':
      return row['reversed'] || row['bank_reference'] ? [] : ['reverse'];
    case 'payments':
      return row['reversed'] ? [] : row['bank_reference'] ? ['unmatch'] : ['reconcile', 'reverse'];
    case 'manual-entries':
      return ['undo'];
    case 'recurring-expenses':
      return row['active'] ? ['stop'] : [];
    case 'advances':
      return Number(row['remaining']) > 0 ? ['allocate'] : [];
    case 'lots':
      return operate ? ['hold'] : [];
    case 'transfers':
      if (!operate) return [];
      if (status === 'draft') return owner ? ['approve', 'cancel'] : ['cancel'];
      return status === 'approved'
        ? ['send', 'cancel']
        : status === 'in_transit'
          ? ['receive']
          : [];
    case 'leads':
      return row['customer'] || row['stage'] === 'lost' ? [] : ['follow', 'convert', 'lose'];
    case 'employees':
      return row['active'] && (c.hr_access || c.role === 'hr') ? ['exit'] : [];
    case 'quotes':
      return row['order'] ? [] : row['approved'] ? ['convert'] : owner ? ['approve'] : [];
    case 'expenses':
      if (!finance.includes(c.role)) return [];
      return status === 'submitted'
        ? ['approve', 'reject']
        : status === 'approved'
          ? ['reimburse']
          : [];
    case 'attendance':
      return c.hr_access || c.role === 'hr' ? ['correct'] : [];
    case 'leave':
      if (!c.hr_access && c.role !== 'hr') return [];
      return status === 'pending' ? ['approve', 'reject'] : status === 'approved' ? ['cancel'] : [];
    case 'payslips':
      if (!c.hr_access || !finance.includes(c.role)) return [];
      return status === 'draft' ? ['finalize'] : status === 'finalized' ? ['pay'] : [];
    case 'tasks':
      return status === 'open' && (row['assignee'] === user || owner || c.role === 'manager')
        ? ['complete', 'comment']
        : ['comment'];
    case 'time-entries':
      return !row['approved'] && row['user'] !== user ? ['approve'] : [];
    case 'tickets':
      return status === 'open' && row['assigned_to'] === user
        ? ['resolve']
        : status === 'resolved' && row['opened_by'] === user
          ? ['reopen']
          : [];
    case 'documents':
      return ['preview', 'download'];
    case 'notifications':
      return row['read'] ? [] : ['read'];
    default:
      return [];
  }
}
export const actionFields: Record<string, Field[]> = {
  correct: [
    field('start', 'Corrected start (IST)', 'datetime-local'),
    field('end', 'Corrected end (IST)', 'datetime-local'),
    field('break_minutes', 'Break minutes', 'text'),
    reason,
  ],
  allocate: [link('invoice', 'Customer invoice', 'invoices'), amount],
  reconcile: [
    field('bank_reference', 'Bank statement reference'),
    date('cleared_on', 'Cleared date'),
    amount,
  ],
  unmatch: [reason],
  change: [
    ...grant,
    field('hr_access', 'Sensitive HR access', 'flag'),
    field('active', 'Active membership', 'flag'),
  ],
  receive: [field('counted', 'Units received', 'number')],
  hold: [field('held', 'Total units on hold', 'number')],
  follow: [field('notes', 'Notes'), field('follow_up', 'Next follow-up', 'date', true)],
  lose: [field('notes', 'Loss reason')],
  comment: [field('text', 'Add a comment')],
  reverse: [reason],
  resolve: [field('resolution', 'Resolution')],
  close: [date('through', 'Lock all posting dates through')],
  approve: [field('rate', 'Approved hourly rate (INR)', 'money')],
};
