// Almacén mínimo sobre IndexedDB: un documento de estado y los bytes de las fotos.
export interface BlobRecord {
  bytes: ArrayBuffer;
  mime: string;
}

export class DemoStore {
  private db: Promise<IDBDatabase> | null = null;
  private readonly factory: IDBFactory;
  private readonly name: string;

  constructor(factory: IDBFactory, name: string) {
    this.factory = factory;
    this.name = name;
  }

  private open(): Promise<IDBDatabase> {
    this.db ??= new Promise((resolve, reject) => {
      const req = this.factory.open(this.name, 1);
      req.onupgradeneeded = () => {
        req.result.createObjectStore('state');
        req.result.createObjectStore('blobs');
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error ?? new Error('No se pudo abrir IndexedDB'));
    });
    return this.db;
  }

  private async run<T>(
    store: 'state' | 'blobs',
    mode: IDBTransactionMode,
    op: (s: IDBObjectStore) => IDBRequest<T>,
  ): Promise<T> {
    const db = await this.open();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(store, mode);
      const req = op(tx.objectStore(store));
      tx.oncomplete = () => resolve(req.result);
      tx.onerror = () => reject(tx.error ?? new Error('Error de IndexedDB'));
      tx.onabort = () => reject(tx.error ?? new Error('Transacción de IndexedDB abortada'));
    });
  }

  readState<T>(): Promise<T | undefined> {
    return this.run('state', 'readonly', (s) => s.get('db') as IDBRequest<T | undefined>);
  }
  async writeState(value: unknown): Promise<void> {
    await this.run('state', 'readwrite', (s) => s.put(value, 'db'));
  }
  readBlob(id: string): Promise<BlobRecord | undefined> {
    return this.run('blobs', 'readonly', (s) => s.get(id) as IDBRequest<BlobRecord | undefined>);
  }
  async writeBlob(id: string, value: BlobRecord): Promise<void> {
    await this.run('blobs', 'readwrite', (s) => s.put(value, id));
  }
  async deleteBlob(id: string): Promise<void> {
    await this.run('blobs', 'readwrite', (s) => s.delete(id));
  }
  async clear(): Promise<void> {
    await this.run('state', 'readwrite', (s) => s.clear());
    await this.run('blobs', 'readwrite', (s) => s.clear());
  }
}
