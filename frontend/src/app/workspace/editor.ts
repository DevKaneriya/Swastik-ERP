import { Component, inject, input, output, signal, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, Master, Order, Outcome } from '../core/api';
import { Section } from './sections';

interface DraftLine {
  variant: number | null;
  quantity: number;
  unit_price: string;
}
const blank = (): DraftLine => ({ variant: null, quantity: 1, unit_price: '' });
export interface Edit {
  section: Section;
  master?: Master;
  order?: Order;
  action?: string;
  shipment?: number;
}

@Component({ selector: 'app-editor', imports: [FormsModule], templateUrl: './editor.html' })
export class Editor implements OnInit {
  edit = input.required<Edit>();
  saved = output<string>();
  closed = output();
  api = inject(Api);
  error = signal('');
  busy = signal(false);
  options = signal<Record<string, Master[]>>({});
  name = '';
  sku = '';
  barcode = '';
  batches: Record<number, string> = {};
  expiry: Record<number, string> = {};
  held: Record<number, number> = {};
  email = '';
  phone = '';
  terms = 0;
  limit = '';
  category = '';
  brand = '';
  threshold = 0;
  address = '';
  carrier = '';
  proof = '';
  reason = '';
  date = '';
  unit?: number;
  product?: number;
  branch?: number;
  warehouse?: number;
  party?: number;
  lines = [blank()];
  amounts: Record<number, number> = {};
  private key = crypto.randomUUID();
  private previous = '';
  get path() {
    return this.edit().section.path;
  }
  get purchase() {
    return this.path === 'purchase-orders';
  }
  get isOrder() {
    return this.path.endsWith('-orders');
  }
  get action() {
    return this.edit().action;
  }
  get posting() {
    return this.action === 'receive' || this.action === 'dispatch';
  }
  get partyType() {
    return this.purchase ? 'suppliers' : 'customers';
  }
  prices(variant: number | null) {
    const day = new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Kolkata' });
    const seen = new Set<string>();
    return this.choices('prices')
      .filter((r) => r.variant === variant && r.effective! <= day)
      .sort((a, b) => b.effective!.localeCompare(a.effective!))
      .filter((r) => !seen.has(r.name) && seen.add(r.name));
  }
  add() {
    this.lines.push(blank());
  }
  choices(key: string) {
    return (this.options()[key] ?? []).filter((x) => x.active !== false);
  }
  async ngOnInit() {
    const { order, master } = this.edit();
    if (master) {
      this.name = master.name;
      this.category = master.category ?? '';
      this.brand = master.brand ?? '';
      this.threshold = master.low_stock ?? 0;
      this.email = master.email ?? '';
      this.phone = master.phone ?? '';
      this.terms = master.terms_days ?? 0;
      this.limit = master.credit_limit ?? '';
      this.address = master.address ?? '';
      this.barcode = master.barcode ?? '';
      this.sku = master.sku ?? '';
      this.product = master.product;
      this.unit = master.unit;
      this.branch = master.branch;
    }
    if (order) {
      this.date = order.promised_date ?? '';
      this.warehouse = order.warehouse;
      this.party = order.customer ?? order.supplier;
      this.lines = order.lines.map((row) => ({
        variant: row.variant,
        quantity: +row.quantity,
        unit_price: row.unit_price ?? '',
      }));
      for (const row of order.lines)
        this.amounts[row.id] = +row.quantity - Number(row.received ?? row.dispatched ?? 0);
    }
    if (this.action) return;
    const keys = this.isOrder
      ? ['warehouses', this.partyType, 'variants', ...(this.purchase ? [] : ['prices'])]
      : master
        ? []
        : this.path === 'products'
          ? ['units']
          : this.path === 'variants'
            ? ['products', 'units']
            : this.path === 'warehouses'
              ? ['branches']
              : [];
    try {
      this.options.set(
        Object.fromEntries(
          await Promise.all(keys.map(async (k) => [k, await this.api.choices(k, true)])),
        ),
      );
    } catch (e) {
      this.error.set((e as Error).message);
    }
  }
  body(): object {
    if (this.posting)
      return {
        lines: Object.entries(this.amounts)
          .filter(([, v]) => Number(v) > 0)
          .map(([id, quantity]) => ({
            order_line: Number(id),
            quantity: String(quantity),
            ...(this.action === 'receive'
              ? {
                  batch: this.batches[+id] || '',
                  expires: this.expiry[+id] || null,
                  held: this.held[+id] ?? 0,
                }
              : {}),
          })),
      };
    if (this.action === 'deliver') return { carrier_reference: this.carrier, proof: this.proof };
    if (this.action) return this.reason ? { reason: this.reason } : {};
    if (this.isOrder)
      return {
        warehouse: this.warehouse,
        ...(this.purchase
          ? { supplier: this.party, promised_date: this.date || null }
          : { customer: this.party }),
        lines: this.lines.map((line) => ({ ...line, quantity: String(line.quantity) })),
      };
    const creating = !this.edit().master;
    if (this.path === 'variants')
      return creating
        ? {
            low_stock: this.threshold,
            barcode: this.barcode || null,
            sku: this.sku,
            product: this.product,
            unit: this.unit,
          }
        : { low_stock: this.threshold, barcode: this.barcode || null, sku: this.sku };
    if (this.path === 'products' && !creating)
      return { name: this.name, category: this.category, brand: this.brand };
    if (this.path === 'products' && creating)
      return {
        name: this.name,
        sku: this.sku,
        unit: this.unit,
        category: this.category,
        brand: this.brand,
      };
    if (this.path === 'warehouses' && creating) return { name: this.name, branch: this.branch };
    if (['customers', 'suppliers'].includes(this.path))
      return {
        name: this.name,
        address: this.address,
        email: this.email,
        phone: this.phone,
        terms_days: this.terms,
        ...(this.path === 'customers' && this.api.company()?.role === 'owner'
          ? { credit_limit: this.limit || null }
          : {}),
      };
    return { name: this.name };
  }
  async submit() {
    if (this.busy()) return;
    const { master, order, shipment, action } = this.edit();
    const id = master?.id ?? order?.id ?? shipment;
    const body = this.body();
    const payload = JSON.stringify(body);
    if (this.previous !== payload) this.key = crypto.randomUUID();
    this.previous = payload;
    this.busy.set(true);
    this.error.set('');
    try {
      const path = this.path + '/' + (id ? id + '/' : '') + (action ? action + '/' : '');
      const result = await this.api.scoped<Outcome>(
        path,
        id && !action ? 'PATCH' : 'POST',
        body,
        this.key,
      );
      this.saved.emit(
        result.document ? result.document + ' posted.' : action ? 'Action completed.' : 'Saved.',
      );
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.busy.set(false);
    }
  }
}
