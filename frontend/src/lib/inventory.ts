import { ReliefProvider, ResourceCategory } from '../types';

/** Stock a provider can still commit. `available_qty` already excludes reservations. */
export const availableStock = (
  provider: ReliefProvider | undefined,
  category: ResourceCategory
): number =>
  (provider?.resources ?? [])
    .filter((r) => r.category === category)
    .reduce((sum, r) => sum + Math.max(0, r.available_qty), 0);

export interface AllocationItem {
  category: ResourceCategory;
  item_name: string;
  quantity: number;
  unit: string;
}

/** Cargo manifest capped to the provider's stock, without empty entries. */
export const buildAllocation = (
  provider: ReliefProvider | undefined,
  wanted: { food: number; water: number; medicine: number }
): AllocationItem[] => {
  const items: AllocationItem[] = [
    { category: 'FOOD', item_name: 'Emergency Food Packs', quantity: wanted.food, unit: 'packages' },
    { category: 'WATER', item_name: 'Clean Drinking Water', quantity: wanted.water, unit: 'liters' },
    { category: 'MEDICINE', item_name: 'First Aid Kits', quantity: wanted.medicine, unit: 'kits' },
  ];
  return items
    .map((i) => ({ ...i, quantity: Math.min(i.quantity, availableStock(provider, i.category)) }))
    .filter((i) => i.quantity > 0);
};
