import type { Listing, OverallStatus, RequirementCheck } from '../types';

function formatARS(val: number): string {
  return '$' + val.toLocaleString('es-AR');
}

export function applyBudgetToListing(item: Listing, maxBudgetArs: number): Listing {
  const capLabel = `Total mensual ≤ ${formatARS(maxBudgetArs)}`;
  const nextChecks: RequirementCheck[] = item.checks.map((c) => {
    if (c.key !== 'presupuesto') return c;

    if (item.currency.toUpperCase() !== 'ARS') {
      return {
        ...c,
        label: capLabel,
        status: 'no_cumple',
        detail: `Publicado en ${item.currency} (se busca alquiler en pesos hasta ${formatARS(maxBudgetArs)}).`,
      };
    }
    if (item.rent_ars === null || item.rent_ars <= 50_000) {
      return {
        ...c,
        label: capLabel,
        status: 'pendiente',
        detail: 'Consultar valor del alquiler y expensas.',
      };
    }
    if (item.rent_ars > maxBudgetArs) {
      return {
        ...c,
        label: capLabel,
        status: 'no_cumple',
        detail: `Solo el alquiler (${formatARS(item.rent_ars)}) supera el tope de ${formatARS(maxBudgetArs)}.`,
      };
    }
    if (item.total_ars === null) {
      return {
        ...c,
        label: capLabel,
        status: 'pendiente',
        detail: `Falta confirmar monto de expensas (alquiler ${formatARS(item.rent_ars)}).`,
      };
    }
    if (item.total_ars <= maxBudgetArs) {
      const expNote =
        item.expenses_ars === 0 || item.expenses_ars === null
          ? 'sin expensas'
          : `expensas ${formatARS(item.expenses_ars)}`;
      return {
        ...c,
        label: capLabel,
        status: 'cumple',
        detail: `Total ${formatARS(item.total_ars)} (${formatARS(item.rent_ars)} + ${expNote}).`,
      };
    }
    return {
      ...c,
      label: capLabel,
      status: 'no_cumple',
      detail: `Total ${formatARS(item.total_ars)} supera el máximo de ${formatARS(maxBudgetArs)}.`,
    };
  });

  const confirmed_items = nextChecks
    .filter((c) => c.status === 'cumple')
    .map((c) => `${c.label}: ${c.detail}`);
  const pending_questions = nextChecks
    .filter((c) => c.status === 'pendiente')
    .map((c) => c.detail);
  const rejection_reasons = nextChecks
    .filter((c) => c.status === 'no_cumple')
    .map((c) => `${c.label}: ${c.detail}`);

  let overall_status: OverallStatus = 'cumple';
  if (rejection_reasons.length > 0) overall_status = 'no_cumple';
  else if (pending_questions.length > 0) overall_status = 'posible_candidato';

  return {
    ...item,
    checks: nextChecks,
    confirmed_items,
    pending_questions,
    rejection_reasons,
    overall_status,
  };
}
