import { Component, inject, input, output, signal } from '@angular/core';
import { Api } from '../core/api';
interface Preview {
  valid: boolean;
  created: number;
  results: Record<string, string | number>[];
}
@Component({
  selector: 'app-import-products',
  template: ` <details class="my-4">
    <summary>{{ bank() ? 'Reconcile a bank statement' : 'Import products from CSV' }}</summary>
    @if (bank()) {
      <p>
        Use payment numbers, ISO dates, direction in or out, and positive amounts. Confirm only
        after checking every match.
      </p>
      <a
        download="statement.csv"
        href="data:text/csv;charset=utf-8,number%2Cbank_reference%2Ccleared_on%2Cdirection%2Camount%0A"
        >Download CSV template</a
      >
    } @else {
      <p>Use existing unit names. All rows must pass before any products are added.</p>
      <a
        download="products.csv"
        href="data:text/csv;charset=utf-8,name%2Csku%2Cunit%2Ccategory%2Cbrand%0A"
        >Download CSV template</a
      >
    }
    <label
      >Preview up to {{ bank() ? 200 : 100 }} rows<input
        type="file"
        accept=".csv"
        [disabled]="busy()"
        (change)="choose($event)"
    /></label>
    @if (error()) {
      <p role="alert">{{ error() }}</p>
    }
    @if (preview(); as p) {
      <div class="scroll">
        <table>
          <thead>
            <tr>
              <th>Line</th>
              @for (col of columns; track col) {
                <th>{{ col.replaceAll('_', ' ') }}</th>
              }
              <th>Review</th>
            </tr>
          </thead>
          <tbody>
            @for (row of p.results; track row['line']) {
              <tr>
                <td>{{ row['line'] }}</td>
                @for (col of columns; track col) {
                  <td>{{ row[col] }}</td>
                }
                <td>{{ row['error'] || 'Ready' }}</td>
              </tr>
            }
          </tbody>
        </table>
      </div>
      <button class="primary" [disabled]="busy() || !p.valid" (click)="run(true)">
        {{ bank() ? 'Reconcile' : 'Import' }} {{ p.results.length }} rows
      </button>
    }
  </details>`,
})
export class ImportProducts {
  bank = input(false);
  get columns() {
    return this.bank()
      ? ['number', 'bank_reference', 'cleared_on', 'direction', 'amount']
      : ['name', 'sku', 'unit', 'category', 'brand'];
  }
  api = inject(Api);
  company = this.api.company();
  done = output<string>();
  busy = signal(false);
  error = signal('');
  preview = signal<Preview | null>(null);
  csv = '';
  async choose(event: Event) {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    this.preview.set(null);
    if (!file) return;
    if (file.size > 100000) {
      this.error.set('Choose a CSV under 100 KB.');
      return;
    }
    this.busy.set(true);
    try {
      this.csv = await file.text();
      await this.run(false);
    } catch {
      this.error.set('Unable to read the file.');
    } finally {
      this.busy.set(false);
    }
  }
  async run(confirm: boolean) {
    if (this.api.company() !== this.company) return;
    this.error.set('');
    this.busy.set(true);
    try {
      const result = await this.api.scoped<Preview>(
        this.bank() ? 'payments/statement/' : 'products/import/',
        'POST',
        {
          csv: this.csv,
          confirm,
        },
      );
      if (result.created) {
        this.preview.set(null);
        this.csv = '';
        this.done.emit(
          result.created + (this.bank() ? ' payments matched.' : ' products imported.'),
        );
      } else this.preview.set(result);
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.busy.set(false);
    }
  }
}
