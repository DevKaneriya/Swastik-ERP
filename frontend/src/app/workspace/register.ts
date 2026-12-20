import { Component, inject, input, output, signal, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ImportProducts } from './import-products';
import { Api, Page } from '../core/api';
import { Row, Screen, Field, actionFields, actionsFor } from './operations';

@Component({
  selector: 'app-register',
  imports: [FormsModule, ImportProducts],
  templateUrl: './register.html',
})
export class Register implements OnInit {
  follow = output<{ path: string; number: string }>();
  links(key: string, row: Row) {
    const value = row[key];
    if (key === 'allocations' && Array.isArray(value))
      return value.map((a) => ({
        path: row['outgoing'] && !row['is_refund'] ? 'supplier-bills' : 'invoices',
        number: String(a.number),
        label: a.number + ' · ' + a.amount,
      }));
    if (key === 'lines' && Array.isArray(value) && this.path !== 'quotes') {
      return value.flatMap((line) => {
        const sale = this.path === 'invoices';
        const number = String(line.document);
        return [
          {
            path: sale ? 'shipments' : 'receipts',
            number,
            label: number + ' · ' + this.show([line]),
          },
          { path: 'inventory/movements', number, label: 'Movements' },
          ...(sale ? [{ path: 'picks', number, label: 'Batches' }] : []),
        ];
      });
    }
    if (key === 'receipt' || key === 'shipment')
      return [{ path: key + 's', number: String(value), label: String(value) }];
    if (key === 'number' && ['invoices', 'supplier-bills', 'payments'].includes(this.path))
      return [{ path: 'journals', number: String(value), label: String(value) }];
    return [];
  }
  screen = input.required<Screen>();
  api = inject(Api);
  company = this.api.company()!;
  username = this.api.user()!.username;
  loading = signal(false);
  error = signal('');
  notice = signal('');
  board = false;
  rows = signal<Row[]>([]);
  metrics = signal<[string, string][]>([]);
  more = false;
  page = 1;
  search = '';
  editing = signal(false);
  action = '';
  row?: Row;
  options = signal<Record<string, Row[]>>({});
  values: Record<string, string | number> = {};
  allocations: { invoice?: number; amount: string }[] = [];
  lines: { variant?: number; quantity: number; unit_price: string }[] = [];
  previewUrl = '';
  previewText = '';
  closePreview() {
    if (this.previewUrl) URL.revokeObjectURL(this.previewUrl);
    this.previewUrl = this.previewText = '';
  }
  ngOnDestroy() {
    this.closePreview();
  }
  file?: File;
  private key = '';
  private last = '';
  positive(value: unknown) {
    return Number(value) > 0;
  }
  numeric(key: string) {
    return 'amount total outstanding budget cost gross net monthly_salary quantity held returned quarantine counted expected minutes worked_minutes payable_days paid_leave unpaid_leave leave_days'
      .split(' ')
      .includes(key);
  }
  get path() {
    return this.screen().path;
  }
  get canCreate() {
    if (['employees', 'payslips'].includes(this.path))
      return this.company.hr_access || this.company.role === 'hr';
    return (
      this.screen().fields &&
      (!this.screen().createRoles || this.screen().createRoles?.includes(this.company.role))
    );
  }
  get fields(): Field[] {
    if (!this.action)
      return (this.screen().fields ?? []).map((f) =>
        this.review && ['supplier_reference', 'reviewed_total'].includes(f.key)
          ? { ...f, optional: false }
          : f,
      );
    if (this.action === 'approve' && this.path !== 'time-entries') return [];
    return actionFields[this.action] ?? [];
  }
  get report() {
    return this.path.startsWith('journals/');
  }
  get moneySource() {
    return this.values['direction'] === 'out' ? 'supplier-bills' : 'invoices';
  }
  actions(row: Row) {
    if (this.path === 'expenses' && row['actor'] === this.api.user()?.id) return [];
    return actionsFor(this.path, row, this.company, this.username);
  }
  label(key: string) {
    return key.replaceAll('_', ' ').replace(/^./, (s) => s.toUpperCase());
  }
  show(value: unknown): string {
    if (value == null || value === '') return '—';
    if (typeof value === 'boolean') return value ? 'Yes' : 'No';
    if (Array.isArray(value))
      return value
        .map((item) =>
          item.sku
            ? item.sku + ' × ' + Number(item.quantity) + ' @ ' + item.unit_price
            : '#' + item.invoice + ' · ' + item.amount,
        )
        .join('; ');
    if (typeof value === 'string' && /^\d{4}-\d\d-\d\dT.*Z$/.test(value))
      return new Date(value).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' });
    return String(value);
  }
  option(row: Row) {
    return [
      row['number'] ?? '#' + row.id,
      row['name'],
      row['party'],
      row['sku'],
      row['shipment'],
      row['batch'],
      row['title'],
      row['subject'],
      typeof row['warehouse'] === 'string' ? row['warehouse'] : null,
      row['outstanding'] ? 'INR ' + row['outstanding'] : null,
      row['quantity'] != null ? row['quantity'] + ' units' : null,
    ]
      .filter(Boolean)
      .join(' · ');
  }
  selectedMetric = signal('');
  sources = signal<{ path: string; source: string; detail: string; value: string }[]>([]);
  async drill(metric: string) {
    this.sources.set([]);
    this.error.set('');
    this.selectedMetric.set(metric);
    this.loading.set(true);
    try {
      const data = await this.api.scoped<{ results: ReturnType<Register['sources']> }>(
        'journals/dashboard/?metric=' + encodeURIComponent(metric),
      );
      this.sources.set(data.results);
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.loading.set(false);
    }
  }
  ngOnInit() {
    this.search = new URLSearchParams(location.search).get('search') ?? '';
    void this.load();
  }
  async load(page = 1) {
    this.loading.set(true);
    this.page = page;
    this.error.set('');
    this.rows.set([]);
    this.selectedMetric.set('');
    this.more = false;
    history.replaceState(
      null,
      '',
      '?' + new URLSearchParams({ view: this.path, search: this.search }),
    );
    try {
      if (this.path === 'journals/dashboard') {
        const metrics = await this.api.scoped<Record<string, string>>(this.path + '/');
        this.metrics.set(Object.entries(metrics));
      } else {
        const result = await this.api.scoped<Page<Row>>(
          this.path + '/?' + new URLSearchParams({ page: String(page), search: this.search }),
        );
        this.rows.set(result.results);
        this.more = !!result.next;
      }
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.loading.set(false);
    }
  }
  async edit(action = '', row?: Row) {
    this.notice.set('');
    this.error.set('');
    this.closePreview();
    if (action === 'preview' && row) {
      try {
        const file = await this.api.preview(this.path + '/' + row.id + '/download/');
        const name = String(row['name']);
        if (this.path === 'photos' || name.endsWith('.png')) {
          this.previewUrl = URL.createObjectURL(
            new Blob([file], { type: this.path === 'photos' ? 'image/jpeg' : 'image/png' }),
          );
        } else if (name.endsWith('.txt')) this.previewText = (await file.text()) || '(empty)';
        else
          this.previewText = (
            await this.api.scoped<{ text: string }>(this.path + '/' + row.id + '/preview/')
          ).text;
      } catch (e) {
        this.error.set((e as Error).message);
      }
      return;
    }
    if (['pdf', 'download', 'export', 'reminder', 'collection'].includes(action)) {
      const path =
        this.path +
        '/' +
        (row ? row.id + '/' : '') +
        action +
        '/' +
        (action === 'export' ? '?search=' + encodeURIComponent(this.search) : '');
      try {
        await this.api.download(
          path,
          action === 'reminder'
            ? row?.['number'] + '.eml'
            : action === 'collection'
              ? row?.['number'] + '.json'
              : String(
                  row?.['name'] ?? (row?.['number'] ? row['number'] + '.pdf' : this.path + '.csv'),
                ),
        );
      } catch (e) {
        this.error.set((e as Error).message);
      }
      return;
    }
    this.review = '';
    this.action = action;
    this.row = row;
    this.values = {
      paid: 'yes',
      tasks: 'yes',
      tickets: 'yes',
      leads: 'yes',
      direction: 'in',
      role: 'employee',
      branch: '',
      priority: 'normal',
      kind: 'asset',
      internal: 'no',
      half_day: 'no',
      afternoon: 'no',
    };
    if (action === 'change' && row)
      this.values = {
        role: String(row['role']),
        branch: Number(row['branch']) || '',
        active: row['active'] ? 'yes' : 'no',
        hr_access: row['hr_access'] ? 'yes' : 'no',
      };
    this.file = undefined;
    this.last = '';
    this.allocations = [{ amount: '' }];
    this.lines = [{ quantity: 1, unit_price: '' }];
    this.editing.set(true);
    this.options.set({});
    const sources = this.fields.flatMap((field) => (field.source ? [field.source] : []));
    if (!action && this.path === 'payments') sources.push('invoices', 'supplier-bills');
    if (!action && this.path === 'quotes') sources.push('variants');
    if (!sources.length) return;
    this.loading.set(true);
    try {
      const options: Record<string, Row[]> = {};
      for (const source of sources) {
        options[source] = [];
        for (let page = 1; ; page++) {
          if (this.api.company() !== this.company) return;
          const result = await this.api.scoped<Page<Row>>(
            source + '/?active=true&page_size=100&page=' + page,
          );
          options[source].push(
            ...result.results.filter(
              (row) => this.path !== 'refunds' || Number(row['outstanding']) < 0,
            ),
          );
          if (!result.next) break;
        }
      }
      this.options.set(options);
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.loading.set(false);
    }
  }
  review = '';
  async extract(event: Event) {
    const upload = (event.target as HTMLInputElement).files?.[0];
    if (!upload) return;
    this.loading.set(true);
    this.error.set('');
    this.review = '';
    const form = new FormData();
    form.set('file', upload);
    this.values = {};
    try {
      const draft = await this.api.scoped<{
        order: number | null;
        supplier_reference: string;
        due_date: string;
        reviewed_total: string;
        missing: string[];
        duplicate: boolean;
      }>('reports/draft/', 'POST', form);
      this.values = {
        order: draft.order ?? '',
        supplier_reference: draft.supplier_reference,
        due_date: draft.due_date,
        reviewed_total: draft.reviewed_total,
      };
      this.review =
        'Draft only. ' +
        (draft.duplicate ? 'Duplicate supplier reference. ' : '') +
        (draft.missing.length
          ? 'Missing: ' + draft.missing.join(', ')
          : 'Verify all extracted fields.');
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.loading.set(false);
    }
  }
  chooseFile(event: Event) {
    this.file = (event.target as HTMLInputElement).files?.[0];
  }
  async body() {
    const data: Record<string, unknown> = {};
    for (const f of this.fields) {
      const value = this.values[f.key];
      if (f.optional && (value == null || value === '')) continue;
      if (f.type === 'file') {
        const file = this.file;
        if (!file || file.size > 1048576) throw new Error('Choose a file up to 1 MiB.');
        data['name'] = file.name;
        data['content'] = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result).split(',')[1]);
          reader.onerror = () => reject(new Error('Cannot read file.'));
          reader.readAsDataURL(file);
        });
      } else if (f.type === 'paid' || f.type === 'flag') data[f.key] = value === 'yes';
      else if (f.type === 'month') data[f.key] = value + '-01';
      else if (f.type === 'datetime-local') data[f.key] = value + ':00+05:30';
      else if (f.type !== 'direction') data[f.key] = value;
    }
    if (!this.action && this.path === 'payments') data['allocations'] = this.allocations;
    if (!this.action && this.path === 'quotes') data['lines'] = this.lines;
    if (!this.action && this.path === 'counts')
      data['expected'] = this.options()['lots'].find((r) => r.id === data['lot'])?.['quantity'];
    return data;
  }
  async submit() {
    if (this.loading()) return;
    this.loading.set(true);
    this.error.set('');
    try {
      const data = await this.body();
      if (this.api.company() !== this.company) return;
      const serialized = JSON.stringify(data);
      if (serialized !== this.last) this.key = crypto.randomUUID();
      this.last = serialized;
      const path =
        this.path +
        '/' +
        (this.row ? this.row.id + '/' : '') +
        (this.action ? this.action + '/' : '');
      const result = await this.api.scoped<{ id: number; number?: string; code?: string }>(
        path,
        'POST',
        data,
        this.key,
      );
      this.editing.set(false);
      this.notice.set(
        result.code
          ? 'Private invitation code (shown once, valid 48 hours): ' + result.code
          : (result.number ?? '#' + result.id) + ' saved.',
      );
      if (this.api.company() === this.company) {
        this.search = '';
        await this.load();
      }
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.loading.set(false);
    }
  }
}
