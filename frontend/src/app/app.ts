import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, Company, Page } from './core/api';
import { Workspace } from './workspace/workspace';

@Component({ selector: 'app-root', imports: [FormsModule, Workspace], templateUrl: './app.html' })
export class App {
  api = inject(Api);
  busy = signal(true);
  error = signal('');
  companies = signal<Company[]>([]);
  invite = '';
  joining = false;
  recovering = false;
  recoveryCode = '';
  sessions = signal<{ id: number; created_at: string; expires_at: string }[]>([]);
  currentPassword = '';
  replacement = '';
  async inspect() {
    this.error.set('');
    try {
      this.sessions.set(
        (
          await this.api.request<{
            results: { id: number; created_at: string; expires_at: string }[];
          }>('auth/sessions/')
        ).results,
      );
    } catch (e) {
      this.error.set((e as Error).message);
    }
  }
  async revoke(id: number) {
    try {
      await this.api.request('auth/sessions/' + id + '/revoke/', 'POST');
      await this.inspect();
    } catch (e) {
      this.error.set((e as Error).message);
    }
  }
  async changePassword() {
    try {
      await this.api.request('auth/password/', 'POST', {
        current: this.currentPassword,
        replacement: this.replacement,
      });
      await this.signOut();
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.currentPassword = '';
      this.replacement = '';
    }
  }
  username = '';
  password = '';
  constructor() {
    void this.signIn(true);
  }
  switchCompany() {
    this.api.company.set(null);
    history.replaceState(null, '', '/');
    void this.signIn(false, true);
  }
  async signIn(restore = false, switching = false) {
    this.error.set('');
    this.sessions.set([]);
    this.currentPassword = '';
    this.replacement = '';
    this.companies.set([]);
    this.busy.set(true);
    try {
      if (this.recovering && !restore && !switching) {
        await this.api.recover(this.username, this.recoveryCode.trim(), this.password);
        this.recovering = false;
        this.recoveryCode = '';
      }
      if (this.joining && !restore && !switching) {
        this.username = (await this.api.accept(this.invite.trim(), this.password)) ?? '';
        this.invite = '';
        this.joining = false;
      }
      if (!switching) await this.api.login(restore ? undefined : this.username, this.password);
      this.password = '';
      const companies: Company[] = [];
      for (let page = 1; ; page++) {
        const choices = await this.api.request<Page<Company>>(
          'companies/?page_size=100&page=' + page,
        );
        companies.push(...choices.results);
        if (!choices.next) break;
      }
      this.companies.set(companies);
    } catch (e) {
      if (!restore || this.api.user()) this.error.set((e as Error).message);
    } finally {
      this.busy.set(false);
    }
  }
  async signOut() {
    try {
      await this.api.logout();
      this.companies.set([]);
      this.error.set('');
      history.replaceState(null, '', '/');
    } catch {
      this.error.set('Could not sign out. Check your connection and retry.');
    }
  }
}
