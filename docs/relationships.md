# Trading, people and work relationships

```mermaid
erDiagram
    User ||--o{ Membership : holds
    Membership ||--o{ SavedReport : schedules
    Company ||--o{ Membership : grants
    Company ||--o{ Branch : owns
    Branch ||--o{ Warehouse : contains
    Product ||--|{ Variant : identifies
    Unit ||--o{ Variant : measures
    Supplier ||--o{ PurchaseOrder : supplies
    PurchaseOrder ||--|{ PurchaseOrderLine : orders
    PurchaseOrderLine ||--o{ ReceiptLine : receives
    Receipt ||--|{ ReceiptLine : records
    Customer ||--o{ SalesOrder : requests
    SalesOrder ||--|{ SalesOrderLine : orders
    SalesOrderLine ||--o| Reservation : reserves
    SalesOrderLine ||--o{ ShipmentLine : dispatches
    Shipment ||--|{ ShipmentLine : records
    Variant ||--o{ StockBalance : counts
    Warehouse ||--o{ StockBalance : holds
    StockBalance ||--o{ StockMovement : changes
    ReceiptLine ||--o| StockMovement : adds
    ShipmentLine ||--o| StockMovement : subtracts
    ReceiptLine ||--o{ Lot : originates
    StockBalance ||--o{ Lot : contains
    Lot ||--o{ Pick : supplies
    ShipmentLine ||--o{ Pick : consumes
    Pick ||--o{ StockReturn : traces
    StockReturn ||--o| CreditNote : authorizes
    Lot ||--o{ Transfer : sends
    Transfer ||--o{ StockMovement : posts
    Lot ||--o{ StockCount : reconciles
    Quote |o--o| SalesOrder : converts
    Invoice ||--|{ InvoiceLine : snapshots
    ShipmentLine |o--o{ InvoiceLine : billed
    ReceiptLine |o--o{ InvoiceLine : matched
    Payment ||--|{ Allocation : splits
    Invoice ||--o{ Allocation : settles
    Invoice ||--o{ CreditNote : offsets
    Journal |o--o| Journal : reverses
    Employee ||--o{ Attendance : records
    Employee ||--o{ Leave : requests
    Employee ||--o{ Payslip : receives
    Project ||--o{ Task : plans
    Task ||--o{ TimeEntry : costs
    Project |o--o{ Expense : incurs
    Project |o--o{ Attachment : restricts
    Ticket |o--o{ Attachment : restricts
```

Company foreign keys on business records are omitted for clarity. Both order
types select one warehouse and each line one variant. A movement has one source: a receipt line, shipment line, transfer,
return or count. A reservation changes what can be promised, not what is physically
present. Available units exclude reserved, expired and held
stock without subtracting held units twice on expired lots. In-transit stock
is separate from both warehouse balances.

An invoice is either a customer invoice or supplier bill. Only one active line
can bill a given shipment or receipt line. Each journal stores one debit and
one credit using the same amount; its source identifies the posting. A private
attachment has exactly one parent, never a public storage path.
