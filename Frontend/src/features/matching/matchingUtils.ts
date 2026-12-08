const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
})

export function formatMatchingRent(amountPaise: number): string {
  return currency.format(amountPaise / 100)
}

export function formatMatchingLabel(value: string): string {
  return value.toLowerCase().split('_').map((part) => part[0].toUpperCase() + part.slice(1)).join(' ')
}
