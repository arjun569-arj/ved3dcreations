/**
 * Delivery estimate shown to shoppers. Adjust these if your dispatch times change.
 * Sundays are not working days.
 */
export const DISPATCH_WORKING_DAYS = 2;   // ready-made products
export const TRANSIT_DAYS = [3, 6];        // courier, anywhere in India

function addWorkingDays(date, n) {
  const d = new Date(date);
  while (n > 0) {
    d.setDate(d.getDate() + 1);
    if (d.getDay() !== 0) n -= 1;
  }
  return d;
}

export function deliveryWindow(dispatchDays = DISPATCH_WORKING_DAYS, from = new Date()) {
  const shipped = addWorkingDays(from, dispatchDays);
  const earliest = new Date(shipped);
  const latest = new Date(shipped);
  earliest.setDate(earliest.getDate() + TRANSIT_DAYS[0]);
  latest.setDate(latest.getDate() + TRANSIT_DAYS[1]);
  const fmt = (d) => d.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' });
  return `${fmt(earliest)} – ${fmt(latest)}`;
}
