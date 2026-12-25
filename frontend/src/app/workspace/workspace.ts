import { Component, inject, input, output, signal, OnInit } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Api, Company, Master, Page, Order, Balance, Movement, Posting } from '../core/api';
import { sections, Section, actions } from './sections';
import { Reports } from './reports';
import { Dashboard } from './dashboard';
import { ImportProducts } from './import-products';
import { Register } from './register';
import { Screen, screens } from './operations';
import { Edit, Editor } from './editor';

/** Outline paths on a 24px grid, one per menu group. */
const icons: Record<string, string> = {
  Overview: 'M4 4h7v9H4zM13 4h7v5h-7zM13 11h7v9h-7zM4 15h7v5H4z',
  Inventory: 'm12 3 8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9',
  Purchasing: 'M3 4h2l2.5 11h10L20 7H6M9 20h.01M16 20h.01',
  Sales: 'M4 17l5-5 4 4 7-8M15 8h5v5',
  'Master data': 'm12 4 9 4.5-9 4.5-9-4.5zM3 13l9 4.5 9-4.5',
  Insights: 'M5 20v-7M12 20V4M19 20v-11',
  Finance: 'M4 7h16v12H4zM4 7l11-3v3M15 13h5',
  People:
    'M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7M3 20c0-7 12-7 12 0M16 4.5a3.5 3.5 0 0 1 0 6M18 14.500c2 .8 3 2.700 3 5.500',
  Work: 'M4 6l1.500 1.500L8 5M4 13l1.500 1.500L8 12M12 7h8M12 14h8M12 20h8',
  Administration: 'M4 7h9M17 7h3M15 5v4M4 17h3M11 17h9M9 15v4',
};

@Component({
  selector: 'app-workspace',
  imports: [
    ImportProducts,
    Dashboard,
    Reports,
    Register,
    Editor,
    FormsModule,
    DatePipe,
    DecimalPipe,
    MatProgressBarModule,
  ],
  templateUrl: './workspace.html',
})
export class Workspace implements OnInit {
  company = input.required<Company>();
  switchCompany = output();
  signOut = output();
  api = inject(Api);
  menu = false;
  current = signal(sections[0]);
  editor = signal<Edit | null>(null);
  branches = signal<Master[]>([]);
  result = signal<Page<unknown> | null>(null);
  busy = signal(false);
  error = signal('');
  notice = signal('');
  search = '';
  navigationSearch = '';
  openGroup = '';
  page = 1;
  private sequence = 0;
  async manifest(id: number) {
    try {
      await this.api.download('shipments/' + id + '/manifest/', 'shipment-' + id + '.json');
    } catch (e) {
      this.error.set((e as Error).message);
    }
  }
  async printLabel(row: Master) {
    try {
      await this.api.download('variants/' + row.id + '/label/', 'label-' + row.id + '.pdf');
    } catch (e) {
      this.error.set((e as Error).message);
    }
  }
  get operation() {
    return this.current().operation ? (this.current() as Screen) : null;
  }
  get nav(): Section[] {
    const role = this.company().role;
    const base = ['owner', 'accountant', 'sales', 'warehouse'].includes(role)
      ? sections.filter((s) => !s.hide?.includes(role))
      : [];
    const all = [
      ...base,
      { path: 'reports', title: 'Reports', group: 'Insights' },
      ...screens.filter((s) => !s.roles || s.roles.includes(role)),
    ];
    // Overview leads the menu and, as the first entry, is the landing screen.
    return [...new Set(['Overview', ...all.map((s) => s.group)])].flatMap((g) =>
      all.filter((s) => s.group === g),
    );
  }
  get owner() {
    return this.company().role === 'owner';
  }
  get filteredNav(): Section[] {
    const query = this.navigationSearch.trim().toLocaleLowerCase();
    return query
      ? this.nav.filter((item) => `${item.title} ${item.group}`.toLocaleLowerCase().includes(query))
      : this.nav;
  }
  get navGroups() {
    const items = this.filteredNav;
    return [...new Set(items.map((item) => item.group))].map((name) => {
      const own = items.filter((item) => item.group === name);
      return { name, icon: icons[name], items: own, paths: own.map((item) => item.path) };
    });
  }
  get canEdit() {
    return (
      this.owner ||
      (this.company().role === 'sales' &&
        ['customers', 'sales-orders'].includes(this.current().path))
    );
  }
  get canShip() {
    return this.owner || this.company().role === 'warehouse';
  }
  get isOrder() {
    return this.current().path.endsWith('-orders');
  }
  get masters() {
    return this.result()?.results as Master[];
  }
  get orders() {
    return this.result()?.results as Order[];
  }
  get balances() {
    return this.result()?.results as Balance[];
  }
  get movements() {
    return this.result()?.results as Movement[];
  }
  get postings() {
    return this.result()?.results as Posting[];
  }
  actions(order: Order) {
    return actions(this.current().path, order.status, this.company().role);
  }
  ngOnInit() {
    const params = new URLSearchParams(location.search);
    this.current.set(this.nav.find((s) => s.path === params.get('view')) ?? this.nav[0]);
    this.search = params.get('search') ?? '';
    void this.api
      .choices('branches')
      .then((b) => this.branches.set(b))
      .catch(() => this.error.set('Cannot load branches.'));
    void this.load();
  }
  reviewUnits() {
    this.go(sections.find((s) => s.path === 'units')!);
  }
  follow(path: string, number: string) {
    const target = this.nav.find((section) => section.path === path);
    if (target) this.go(target, number);
  }
  go(section: Section, search = '') {
    this.current.set(section);
    this.menu = false;
    this.search = search;
    this.notice.set('');
    this.editor.set(null);
    void this.load();
  }
  async load(page = 1) {
    const seq = ++this.sequence;
    this.page = page;
    this.error.set('');
    this.busy.set(true);
    this.result.set(null);
    const params = new URLSearchParams({ search: this.search, page: String(page) });
    history.replaceState(
      null,
      '',
      '?' + new URLSearchParams({ view: this.current().path, search: this.search }),
    );
    try {
      if (this.operation || this.current().path === 'reports') return;
      const data = await this.api.scoped<Page<unknown>>(this.current().path + '/?' + params);
      if (seq === this.sequence) this.result.set(data);
    } catch (e) {
      if (seq === this.sequence) this.error.set((e as Error).message);
    } finally {
      if (seq === this.sequence) this.busy.set(false);
    }
  }
  open(values: Partial<Edit> = {}) {
    this.notice.set('');
    this.editor.set({ section: this.current(), ...values });
  }
  saved(message: string) {
    this.editor.set(null);
    this.notice.set(message);
    void this.load();
  }
}
