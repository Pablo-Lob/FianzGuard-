// Comparativa ENTRADA/SALIDA y cálculo orientativo de la fianza. El desgaste normal nunca suma.
import type { Change, ComparisonItem, ComparisonOut, ElementStatus, InspectionDetail } from '../api/types.ts';

const RANK: Record<ElementStatus, number> = { BUENO: 0, DESGASTE_NORMAL: 1, DANADO: 2, FALTA: 3 };

export function compareStatus(entry: ElementStatus | null, exit: ElementStatus | null): Change {
  if (entry === null || exit === null) return 'SIN_DATOS';
  if (RANK[exit] > RANK[entry]) return 'EMPEORA';
  return RANK[exit] < RANK[entry] ? 'MEJORA' : 'IGUAL';
}

export function isImputable(entry: ElementStatus | null, exit: ElementStatus | null): boolean {
  return compareStatus(entry, exit) === 'EMPEORA' && (exit === 'DANADO' || exit === 'FALTA');
}

export function buildComparison(entry: InspectionDetail, exit: InspectionDetail, depositCents: number): ComparisonOut {
  const before = new Map(
    entry.rooms.flatMap((r) => r.elements.map((e) => [`${r.position}:${e.position}`, e] as const)),
  );
  const items: ComparisonItem[] = exit.rooms.flatMap((r) =>
    r.elements.map((e) => {
      const old = before.get(`${r.position}:${e.position}`);
      const entryStatus = old?.status ?? null;
      return {
        room: r.name,
        element: e.name,
        entry_status: entryStatus,
        exit_status: e.status,
        change: compareStatus(entryStatus, e.status),
        imputable: isImputable(entryStatus, e.status),
        entry_photos: old?.photos ?? [],
        exit_photos: e.photos,
        entry_note: old?.note ?? '',
        exit_note: e.note,
      };
    }),
  );
  const worsened = items.filter((i) => i.change === 'EMPEORA');
  return {
    entry_id: entry.id,
    exit_id: exit.id,
    deposit_cents: depositCents,
    items,
    summary: {
      worsened: worsened.length,
      imputable: items.filter((i) => i.imputable).length,
      wear: worsened.filter((i) => i.exit_status === 'DESGASTE_NORMAL').length,
    },
  };
}

/** `costs` va alineado con `items`; solo cuentan los imputables. */
export function estimateDeposit(
  items: readonly ComparisonItem[],
  costs: readonly number[],
  depositCents: number,
): { deductedCents: number; returnedCents: number; excessCents: number } {
  const deductedCents = items.reduce((sum, item, i) => (item.imputable ? sum + Math.max(0, costs[i] || 0) : sum), 0);
  return {
    deductedCents,
    returnedCents: Math.max(0, depositCents - deductedCents),
    excessCents: Math.max(0, deductedCents - depositCents),
  };
}
