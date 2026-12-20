import { Role } from '../core/api';
export type Section = {
  path: string;
  title: string;
  group: string;
  operation?: boolean;
  single?: string;
  hide?: Role[];
};
export const sections: Section[] = [
  { group: 'Inventory', path: 'inventory/balances', title: 'Stock balances' },
  { group: 'Inventory', path: 'inventory/movements', title: 'Stock movements', hide: ['sales'] },
  {
    group: 'Purchasing',
    path: 'purchase-orders',
    title: 'Purchase orders',
    single: 'purchase order',
    hide: ['sales'],
  },
  { group: 'Purchasing', path: 'receipts', title: 'Goods receipts', hide: ['sales'] },
  { group: 'Sales', path: 'sales-orders', title: 'Sales orders', single: 'sales order' },
  { group: 'Sales', path: 'shipments', title: 'Shipments' },
  { group: 'Master data', path: 'products', title: 'Products', single: 'product' },
  { group: 'Master data', path: 'variants', title: 'Variants', single: 'variant' },
  { group: 'Master data', path: 'units', title: 'Units', single: 'unit' },
  { group: 'Master data', path: 'warehouses', title: 'Warehouses', single: 'warehouse' },
  {
    group: 'Master data',
    path: 'suppliers',
    title: 'Suppliers',
    single: 'supplier',
    hide: ['sales', 'warehouse'],
  },
  {
    group: 'Master data',
    path: 'customers',
    title: 'Customers',
    single: 'customer',
    hide: ['warehouse'],
  },
];
export function actions(path: string, status: string, role: Role): string[] {
  const owner = role === 'owner',
    warehouse = owner || role === 'warehouse',
    sales = owner || role === 'sales';
  if (path === 'purchase-orders') {
    if (status === 'draft' && owner) return ['approve', 'reject', 'cancel'];
    if (status === 'approved' && warehouse) return owner ? ['receive', 'cancel'] : ['receive'];
    if (status === 'partly_received' && warehouse)
      return owner ? ['receive', 'close'] : ['receive'];
  } else {
    if (['draft', 'backordered'].includes(status) && sales)
      return [
        'confirm',
        ...(status === 'draft' ? ['backorder'] : []),
        ...(owner ? ['override'] : []),
        'cancel',
      ];
    if (['confirmed', 'partly_dispatched'].includes(status))
      return [...(warehouse ? ['dispatch'] : []), ...(sales ? ['cancel'] : [])];
  }
  return [];
}
