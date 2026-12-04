/** Normalize monetary values returned as numbers or decimal strings by the API. */
export function validRentAmount(value: number | string | null | undefined): number | null {
  if (value === null || value === undefined) return null;
  if (typeof value === "string" && !value.trim()) return null;
  const amount = Number(value);
  return Number.isFinite(amount) && amount > 0 ? amount : null;
}

/** Median of valid comparable rents. Never infer a median from invalid evidence. */
export function comparableRentSummary(
  records: readonly { monthly_rent: number | string | null | undefined }[],
): { median: number | null; count: number } {
  const rents = records
    .map(record => validRentAmount(record.monthly_rent))
    .filter((rent): rent is number => rent !== null)
    .sort((a, b) => a - b);
  const count = rents.length;
  if (count === 0) return { median: null, count: 0 };
  const middle = Math.floor(count / 2);
  const median = count % 2 === 0
    ? (rents[middle - 1] + rents[middle]) / 2
    : rents[middle];
  return { median, count };
}
