// At 3% with half-even rounding, 17 credits is the first amount with a positive fee.
export const MIN_PAYMENT_AMOUNT = 17;

export function roundedFee(amount: bigint): bigint {
  const scaled = amount * 3n;
  const whole = scaled / 100n;
  const remainder = scaled % 100n;
  return whole + (remainder > 50n || (remainder === 50n && whole % 2n === 1n) ? 1n : 0n);
}
