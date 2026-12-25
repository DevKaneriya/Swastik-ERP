import { Component, ElementRef, inject, OnInit, output, signal, viewChild } from '@angular/core';
import { NgTemplateOutlet } from '@angular/common';
import { Api } from '../core/api';

type Source = { path: string; source: string; detail: string; value: string };
type ReportRow = Record<string, string | number | null>;
type Part = { name: string; value: number; color: string };
type Slice = Part & { dash: string; offset: number; share: number };
type Table = { columns: string[]; rows: string[][] };
type Chart<T> = { data: T; table: Table };
type Tip = { x: number; y: number; title: string; parts: { label: string; color?: string }[] };

const MONTHS = 6;
const IN = '#257de0';
const OUT = '#f47230';
const AVAILABLE = '#00b894';
const HELD = '#6a4ce2';
const OTHER = '#8b95a7';
// Adjacent-pair colour-blind separation was validated in this order. Keep the order.
const PRODUCTS = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac'];
const AGING: [string, string, string][] = [
  ['Current', 'Not yet due', '#00a88a'],
  ['1-30', '1–30 days', '#f2a600'],
  ['31-60', '31–60 days', '#e0532f'],
  ['61-90', '61–90 days', '#b0267a'],
  ['90+', 'Over 90 days', '#5b3cc4'],
];

const exact = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' });
const compact = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  notation: 'compact',
  maximumFractionDigits: 1,
});
const whole = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });

/** Last months as YYYY-MM, oldest first, ending with the current month in IST. */
function recentMonths(count: number): string[] {
  const [year, month] = new Date()
    .toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' })
    .split('-')
    .map(Number);
  return Array.from({ length: count }, (_, i) =>
    new Date(Date.UTC(year, month - count + i, 1)).toISOString().slice(0, 7),
  );
}
function monthName(key: string, year = false) {
  return new Date(key + '-01T00:00:00Z').toLocaleDateString('en-IN', {
    month: 'short',
    ...(year ? { year: 'numeric' } : {}),
    timeZone: 'UTC',
  });
}
/** Round axis steps covering the largest value, from zero upwards. */
function axis(max: number): number[] {
  const raw = max / 4;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((n) => n * power).find((n) => n >= raw)!;
  return Array.from({ length: Math.ceil(max / step) + 1 }, (_, i) => i * step);
}
function sumBy(rows: ReportRow[], key: string, value: string) {
  const totals = new Map<string, number>();
  for (const row of rows) {
    const name = String(row[key]);
    totals.set(name, (totals.get(name) ?? 0) + Number(row[value]));
  }
  return totals;
}

@Component({
  selector: 'app-dashboard',
  imports: [NgTemplateOutlet],
  templateUrl: './dashboard.html',
})
export class Dashboard implements OnInit {
  follow = output<{ path: string; number: string }>();
  api = inject(Api);
  panel = viewChild<ElementRef<HTMLElement>>('panel');
  primary = [
    { key: 'receivable', tint: IN, note: 'Customers owe you' },
    { key: 'payable', tint: OUT, note: 'You owe suppliers' },
    { key: 'revenue', tint: AVAILABLE, note: 'Posted sales, net of returns' },
    { key: 'gross_profit', tint: HELD, note: 'Revenue less cost of sales' },
  ];
  secondary = [
    'cost_of_sales',
    'dispatched_unbilled',
    'inventory_cost',
    'on_hand',
    'available',
    'in_transit',
  ];
  colors = { in: IN, out: OUT, available: AVAILABLE, held: HELD };
  aging = AGING.map(([, name, color]) => ({ name, color }));
  exact = (value: number) => exact.format(value);
  compact = (value: number) => compact.format(value);
  whole = (value: number) => whole.format(value);

  loading = signal(false);
  error = signal('');
  metrics = signal<Record<string, string> | null>(null);
  failed = signal<Record<string, string>>({});
  cash = signal<Chart<{
    ticks: number[];
    top: number;
    months: { name: string; full: string; in: number; out: number }[];
  } | null> | null>(null);
  products = signal<Chart<{ total: number; slices: Slice[] } | null> | null>(null);
  debts = signal<Chart<{ name: string; total: number; parts: Part[] }[]> | null>(null);
  stock = signal<Chart<{
    top: number;
    more: number;
    rows: { sku: string; available: number; held: number }[];
  } | null> | null>(null);

  selected = signal('');
  sources = signal<Source[]>([]);
  drilling = signal(false);
  drillError = signal('');
  tip = signal<Tip | null>(null);

  ngOnInit() {
    history.replaceState(null, '', '?' + new URLSearchParams({ view: 'journals/dashboard' }));
    void this.load();
  }
  label(key: string) {
    return key.replaceAll('_', ' ').replace(/^./, (s) => s.toUpperCase());
  }
  figure(key: string) {
    const value = Number(this.metrics()?.[key] ?? 0);
    return ['on_hand', 'available', 'in_transit'].includes(key)
      ? whole.format(value) + ' units'
      : exact.format(value);
  }
  note(item: { key: string; note: string }) {
    const m = this.metrics();
    const revenue = Number(m?.['revenue']);
    return item.key === 'gross_profit' && revenue > 0
      ? ((Number(m!['gross_profit']) / revenue) * 100).toFixed(1) + '% of revenue'
      : item.note;
  }
  async load() {
    if (this.loading()) return;
    this.loading.set(true);
    this.error.set('');
    this.failed.set({});
    this.selected.set('');
    this.tip.set(null);
    const months = recentMonths(MONTHS);
    const report = async (card: string, query: string, apply: (rows: ReportRow[]) => void) => {
      try {
        apply((await this.api.scoped<{ results: ReportRow[] }>('reports/?' + query)).results);
      } catch (e) {
        this.failed.update((all) => ({ ...all, [card]: (e as Error).message }));
      }
    };
    const debts: Record<string, ReportRow[]> = {};
    await Promise.all([
      this.api
        .scoped<Record<string, string>>('journals/dashboard/')
        .then((metrics) => this.metrics.set(metrics))
        .catch((e) => this.error.set((e as Error).message)),
      report('cash', 'kind=cash&start=' + months[0] + '-01', (rows) => this.showCash(rows, months)),
      report('products', 'kind=sales', (rows) => this.showProducts(rows)),
      report('stock', 'kind=stock', (rows) => this.showStock(rows)),
      Promise.all(
        ['receivables', 'payables'].map((kind) =>
          report('debts', 'kind=' + kind, (rows) => (debts[kind] = rows)),
        ),
      ).then(() => {
        if (debts['receivables'] && debts['payables']) this.showDebts(debts);
      }),
    ]);
    this.loading.set(false);
  }
  private showCash(rows: ReportRow[], keys: string[]) {
    const months = keys.map((key) => {
      const own = rows.filter((row) => String(row['date']).startsWith(key));
      const total = (field: string) => own.reduce((sum, row) => sum + Number(row[field]), 0);
      return {
        name: monthName(key),
        full: monthName(key, true),
        in: total('incoming'),
        out: total('outgoing'),
      };
    });
    const max = Math.max(...months.flatMap((m) => [m.in, m.out]));
    const ticks = max > 0 ? axis(max) : [];
    this.cash.set({
      data: max > 0 ? { months, ticks, top: ticks[ticks.length - 1] } : null,
      table: {
        columns: ['Month', 'Money in', 'Money out'],
        rows: months.map((m) => [m.full, exact.format(m.in), exact.format(m.out)]),
      },
    });
  }
  private showProducts(rows: ReportRow[]) {
    const ranked = [...sumBy(rows, 'sku', 'net')]
      .filter(([, value]) => value > 0)
      .sort((a, b) => b[1] - a[1]);
    const total = ranked.reduce((sum, [, value]) => sum + value, 0);
    const parts: Part[] = ranked
      .slice(0, PRODUCTS.length)
      .map(([name, value], i) => ({ name, value, color: PRODUCTS[i] }));
    const rest = ranked.slice(PRODUCTS.length).reduce((sum, [, value]) => sum + value, 0);
    if (rest) parts.push({ name: 'All other products', value: rest, color: OTHER });
    let start = 0;
    const slices = parts.map((part) => {
      const share = (part.value / total) * 100;
      const gap = parts.length > 1 ? 0.8 : 0;
      const slice = {
        ...part,
        share,
        dash: Math.max(share - gap, 0.3) + ' 100',
        offset: -start,
      };
      start += share;
      return slice;
    });
    this.products.set({
      data: total ? { total, slices } : null,
      table: {
        columns: ['Product', 'Billed sales'],
        rows: ranked.map(([name, value]) => [name, exact.format(value)]),
      },
    });
  }
  private showDebts(debts: Record<string, ReportRow[]>) {
    const data = [
      { name: 'To collect', kind: 'receivables' },
      { name: 'To pay', kind: 'payables' },
    ].map(({ name, kind }) => {
      const totals = sumBy(debts[kind], 'aging', 'amount');
      const parts = AGING.map(([key, label, color]) => ({
        name: label,
        value: totals.get(key) ?? 0,
        color,
      }));
      return { name, parts, total: parts.reduce((sum, part) => sum + part.value, 0) };
    });
    this.debts.set({
      data,
      table: {
        columns: ['Past due', ...data.map((row) => row.name)],
        rows: AGING.map(([, label], i) => [
          label,
          ...data.map((row) => exact.format(row.parts[i].value)),
        ]),
      },
    });
  }
  private showStock(rows: ReportRow[]) {
    const available = sumBy(rows, 'source', 'available_now');
    const all = [...sumBy(rows, 'source', 'closing')]
      .map(([sku, closing]) => {
        const free = Math.max(available.get(sku) ?? 0, 0);
        return { sku, available: free, held: Math.max(closing - free, 0) };
      })
      .filter((row) => row.available + row.held > 0)
      .sort((a, b) => b.available + b.held - (a.available + a.held));
    this.stock.set({
      data: all.length
        ? {
            top: all[0].available + all[0].held,
            more: Math.max(all.length - 5, 0),
            rows: all.slice(0, 5),
          }
        : null,
      table: {
        columns: ['Product', 'Available', 'Reserved or held'],
        rows: all.map((row) => [row.sku, whole.format(row.available), whole.format(row.held)]),
      },
    });
  }
  point(event: Event, title: string, parts: Tip['parts']) {
    const box = (event.currentTarget as Element).getBoundingClientRect();
    this.tip.set({
      x: Math.min(Math.max(box.left + box.width / 2, 116), innerWidth - 116),
      y: Math.max(box.top, 96),
      title,
      parts,
    });
  }
  async drill(metric: string) {
    this.selected.set(metric);
    this.sources.set([]);
    this.drillError.set('');
    this.drilling.set(true);
    setTimeout(() => this.panel()?.nativeElement.scrollIntoView({ block: 'nearest' }));
    try {
      const data = await this.api.scoped<{ results: Source[] }>(
        'journals/dashboard/?metric=' + encodeURIComponent(metric),
      );
      if (metric === this.selected()) this.sources.set(data.results);
    } catch (e) {
      if (metric === this.selected()) this.drillError.set((e as Error).message);
    } finally {
      if (metric === this.selected()) this.drilling.set(false);
    }
  }
}
