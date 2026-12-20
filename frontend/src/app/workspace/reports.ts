import { Component, inject, signal, output, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, Master } from '../core/api';

type Saved = {
  id: number;
  name: string;
  filters: Record<string, string>;
  frequency: string;
  last_run: string | null;
};
type Result = {
  company: string;
  kind: string;
  path: string;
  as_of: string;
  message: string;
  assistant: boolean;
  results: Record<string, string | number | null>[];
  filters: Record<string, string>;
  totals: Record<string, string>;
};
@Component({ selector: 'app-reports', imports: [FormsModule], templateUrl: './reports.html' })
export class Reports implements OnInit {
  api = inject(Api);
  company = this.api.company()!;
  finance = ['owner', 'accountant'].includes(this.company.role);
  kinds = [
    ...(this.finance
      ? [
          'receivables',
          'payables',
          'cash',
          'sales',
          'purchases',
          'trial',
          'profit_and_loss',
          'balance_sheet',
          'cash_flow',
        ]
      : []),
    ...(this.finance || ['sales', 'warehouse'].includes(this.company.role) ? ['stock'] : []),
    ...(this.finance || this.company.role === 'warehouse' ? ['forecast'] : []),
    'work',
    'people',
    'attendance',
  ];
  kind = this.kinds[0];
  follow = output<{ path: string; number: string }>();
  data = signal<Result | null>(null);
  busy = signal(false);
  error = signal('');
  assistant = signal(false);
  question = 'Who still owes us money?';
  filters: Record<string, string> = {};
  warehouses = signal<Master[]>([]);
  branches = signal<Master[]>([]);
  query = '';
  answer = false;
  columns: string[] = [];
  applied: [string, string][] = [];
  totals: [string, string][] = [];
  get stock() {
    return ['stock', 'forecast'].includes(this.kind);
  }
  saved = signal<Saved[]>([]);
  name = '';
  frequency = 'manual';
  async refreshSaved() {
    if (this.company !== this.api.company()) return;
    try {
      this.saved.set((await this.api.scoped<{ results: Saved[] }>('reports/saved/')).results);
    } catch (e) {
      this.error.set((e as Error).message);
    }
  }
  async save() {
    try {
      await this.api.scoped('reports/saved/', 'POST', {
        name: this.name,
        frequency: this.frequency,
        filters: Object.fromEntries(new URLSearchParams(this.query.split('?')[1])),
      });
      await this.refreshSaved();
    } catch (e) {
      this.error.set((e as Error).message);
    }
  }
  open(view: Saved) {
    const { kind, ...fields } = view.filters;
    this.filters = fields;
    this.kind = kind;
    this.frequency = view.frequency;
    this.name = view.name;
    void this.run();
  }
  async forget(view: Saved) {
    try {
      await this.api.scoped('reports/' + view.id + '/forget/', 'DELETE');
      await this.refreshSaved();
    } catch (e) {
      this.error.set((e as Error).message);
    }
  }
  ngOnInit() {
    void this.refreshSaved();
    if (this.kinds.includes('stock'))
      for (const key of ['warehouses', 'branches'] as const)
        this.api
          .choices(key)
          .then((rows) => this[key].set(rows))
          .catch(() => this.error.set('Could not load locations.'));
    void this.run();
  }
  label(s: string) {
    return s.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase());
  }
  change() {
    this.filters = {};
    void this.run();
  }
  async run(ask = false) {
    if (this.busy()) return;
    this.busy.set(true);
    this.data.set(null);
    this.error.set('');
    this.answer = ask;
    const params = new URLSearchParams({ kind: this.kind });
    for (const [k, v] of Object.entries(this.filters)) if (v) params.set(k, v);
    this.query = 'reports/?' + params;
    try {
      const data = await (ask
        ? this.api.scoped<Result>('reports/ask/', 'POST', { question: this.question })
        : this.api.scoped<Result>(this.query));
      if (!data.results) {
        this.error.set(data.message);
        return;
      }
      this.assistant.set(data.assistant);
      this.columns = [...new Set(data.results.flatMap((r) => Object.keys(r)))];
      this.applied = Object.entries(data.filters);
      this.totals = Object.entries(data.totals);
      this.data.set(data);
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.busy.set(false);
    }
  }
  async download(type: string) {
    try {
      await this.api.download(this.query + '&download=' + type, this.data()!.kind + '.' + type);
    } catch (e) {
      this.error.set((e as Error).message);
    }
  }
}
