import { Injectable, signal } from '@angular/core';
export type Role = 'owner' | 'sales' | 'warehouse' | 'accountant' | 'manager' | 'employee' | 'hr';
export interface Company {
  id: number;
  code: string;
  name: string;
  role: Role;
  hr_access: boolean;
}
export interface Page<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
export interface Identity {
  id: number;
  username: string;
}
export interface Master {
  category?: string;
  brand?: string;
  low_stock?: number;
  id: number;
  name: string;
  active: boolean;
  sku?: string;
  variant?: number;
  effective?: string;
  amount?: string;
  barcode?: string | null;
  address?: string;
  email?: string;
  phone?: string;
  terms_days?: number;
  credit_limit?: string | null;
  unit?: number;
  product?: number;
  branch?: number;
  variants?: number[];
  skus?: string[];
}
export interface Line {
  id: number;
  variant: number;
  sku: string;
  quantity: string;
  unit_price?: string;
  received?: string;
  dispatched?: string;
  reserved?: string;
}
export interface Order {
  party: string;
  location: string;
  id: number;
  number: string;
  warehouse: number;
  supplier?: number;
  customer?: number;
  status: string;
  lines: Line[];
  reason: string;
  address: string;
  promised_date?: string;
}
export interface Balance {
  low_stock: number;
  id: number;
  location: string;
  sku: string;
  on_hand: string;
  reserved: string;
  available: string;
  unavailable: number;
  average_cost?: string;
}
export interface Movement {
  id: number;
  location: string;
  sku: string;
  quantity: string;
  document: string;
  occurred_at: string;
  unit_cost?: string;
}
export interface Posting {
  order_number: string;
  id: number;
  number: string;
  order: number;
  posted_at: string;
  delivered_at?: string;
  carrier_reference?: string;
  proof?: string;
  failure?: string;
  lines: { sku: string; order_line: number; quantity: string }[];
}
export interface Outcome {
  id: number;
  status: string;
  document?: string;
}

function message(value: unknown): string {
  if (typeof value === 'string') return value;
  if (Array.isArray(value)) return value.map(message).join(' ');
  if (value && typeof value === 'object')
    return Object.entries(value)
      .map(([field, error]) => field + ': ' + message(error))
      .join(' ');
  return 'Please try again.';
}

@Injectable({ providedIn: 'root' })
export class Api {
  private access = '';
  private renewing?: Promise<void>;
  readonly user = signal<Identity | null>(null);
  readonly company = signal<Company | null>(null);
  private async auth(action: string, body: object = {}) {
    const cookie = document.cookie.split('; ').find((item) => item.startsWith('csrftoken='));
    const csrf =
      action === 'logout' && cookie
        ? { csrf: decodeURIComponent(cookie.slice('csrftoken='.length)) }
        : await fetch('/api/v1/auth/csrf/').then((r) => r.json());
    const response = await fetch('/api/v1/auth/' + action + '/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf.csrf },
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      const problem = await response.json();
      throw new Error(message(problem.fields ?? problem.detail ?? problem));
    }
    if (action === 'logout' || action === 'reset') return;
    const result = await response.json();
    if (action === 'accept') return result.username as string;
    this.access = result.access;
    return undefined;
  }
  async recover(username: string, code: string, replacement: string) {
    await this.auth('reset', { username, code, replacement });
  }
  async accept(code: string, password: string) {
    return this.auth('accept', { code, password });
  }
  private async renew() {
    // Rotation makes each refresh cookie single use, and tabs share the cookie.
    // Take turns so a second tab sends the replacement, not the spent one.
    const refresh = () => this.auth('refresh');
    this.renewing ??= (
      navigator.locks ? navigator.locks.request('swastik-refresh', refresh) : refresh()
    )
      .then(() => {})
      .catch((err) => {
        // fetch throws TypeError when the server is unreachable: still signed in.
        if (!(err instanceof TypeError)) this.clear();
        throw err;
      })
      .finally(() => {
        this.renewing = undefined;
      });
    return this.renewing;
  }
  private clear() {
    this.access = '';
    this.user.set(null);
    this.company.set(null);
  }
  async logout() {
    await this.renewing;
    await this.auth('logout');
    this.clear();
  }
  async login(username?: string, password?: string) {
    if (username) await this.auth('login', { username, password });
    else await this.renew();
    this.user.set(await this.request<Identity>('auth/me/'));
  }
  private async response(
    path: string,
    method = 'GET',
    body?: object,
    key?: string,
  ): Promise<Response> {
    const token = this.access;
    const send = () =>
      fetch('/api/v1/' + path, {
        method,
        headers: {
          Authorization: 'Bearer ' + this.access,
          ...(body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
          ...(key ? { 'Idempotency-Key': key } : {}),
        },
        body: body instanceof FormData ? body : JSON.stringify(body),
      });
    let response = await send();
    if (response.status === 401 && this.access) {
      if (token === this.access) await this.renew();
      response = await send();
    }
    if (!response.ok) {
      const problem = await response.json().catch(() => ({ detail: 'Server unavailable. Retry.' }));
      throw new Error(message(problem.fields ?? problem.detail ?? problem));
    }
    return response;
  }
  async request<T>(path: string, method = 'GET', body?: object, key?: string): Promise<T> {
    const response = await this.response(path, method, body, key);
    return response.json();
  }
  async preview(path: string) {
    const company = this.company()!;
    const response = await this.response('companies/' + company.id + '/' + path);
    const file = await response.blob();
    if (company !== this.company()) throw new Error('Company changed.');
    return file;
  }
  async download(path: string, name: string) {
    const company = this.company();
    if (!company) return;
    const file = await (await this.response('companies/' + company.id + '/' + path)).blob();
    if (company !== this.company()) return;
    const a = document.createElement('a');
    a.href = URL.createObjectURL(file);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  scoped<T>(path: string, method = 'GET', body?: object, key?: string) {
    return this.request<T>('companies/' + this.company()!.id + '/' + path, method, body, key);
  }
  async choices(resource: string, active = false): Promise<Master[]> {
    const context = this.company();
    const rows: Master[] = [];
    for (let page = 1; ; page++) {
      const data = await this.scoped<Page<Master>>(
        resource + '/?page_size=100&page=' + page + (active ? '&active=true' : ''),
      );
      if (context !== this.company()) return [];
      rows.push(...data.results);
      if (!data.next) return rows;
    }
  }
}
