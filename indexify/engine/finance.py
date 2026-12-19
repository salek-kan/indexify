"""Net profit, brokerage/VAT/tax, and breakeven calculation utilities."""

from __future__ import annotations

from dataclasses import dataclass

from indexify.models.config import FeeTaxConfig


@dataclass(frozen=True)
class ProfitBreakdown:
	"""Itemized net-profit calculation for a single exit tranche.

	Attributes:
		shares: Number of shares in the evaluated tranche.
		entry_price: Cost basis per share.
		exit_price: Current or target exit price per share.
		gross_proceeds: Raw sale proceeds before fees and tax.
		total_fees: Combined buy and sell commissions including VAT.
		tax_amount: Capital-gains tax on positive pre-tax gains.
		net_profit: Final net profit after fees and tax.
		net_return_pct: Net profit divided by buy cost (%).
		price_change_pct: Raw percentage move from entry to exit price.
	"""

	shares: int
	entry_price: float
	exit_price: float
	gross_proceeds: float
	total_fees: float
	tax_amount: float
	net_profit: float
	net_return_pct: float
	price_change_pct: float


def effective_fee_rate(fee_pct: float, vat_pct: float) -> float:
	"""Convert a base brokerage percentage and VAT into a decimal rate.

	Args:
		fee_pct: Base brokerage/exchange fee percentage.
		vat_pct: VAT percentage applied on top of fees.

	Returns:
		Combined decimal fee rate (e.g. 0.0066 for 0.6%+10% VAT).
	"""
	return (fee_pct / 100.0) * (1.0 + vat_pct / 100.0)


def compute_breakeven_price(
	entry_price: float,
	fees: FeeTaxConfig,
) -> float:
	"""Calculate the exact share price that covers round-trip fees.

	Args:
		entry_price: Purchase price per share.
		fees: Brokerage and VAT configuration.

	Returns:
		Breakeven exit price per share (0.0 if entry_price <= 0).
	"""
	if entry_price <= 0:
		return 0.0
	buy_rate = effective_fee_rate(fees.buy_fee_pct, fees.vat_on_fees_pct)
	sell_rate = effective_fee_rate(fees.sell_fee_pct, fees.vat_on_fees_pct)
	denom = max(1e-9, 1.0 - sell_rate)
	return entry_price * (1.0 + buy_rate) / denom


def compute_net_profit(
	entry_price: float,
	exit_price: float,
	shares: int,
	fees: FeeTaxConfig,
) -> ProfitBreakdown:
	"""Compute net profit after buy/sell fees, VAT, and capital-gains tax.

	Args:
		entry_price: Entry cost per share or baseline index level.
		exit_price: Current live price or index level.
		shares: Shares in the tranche (0 for pure index watch).
		fees: Brokerage, VAT, and capital-gains tax configuration.

	Returns:
		ProfitBreakdown with gross proceeds, fees, tax, and net profit.
	"""
	price_pct = (
		((exit_price - entry_price) / entry_price) * 100.0
		if entry_price > 0
		else 0.0
	)
	if shares <= 0 or entry_price <= 0:
		return ProfitBreakdown(
			shares=max(0, shares),
			entry_price=entry_price,
			exit_price=exit_price,
			gross_proceeds=0.0,
			total_fees=0.0,
			tax_amount=0.0,
			net_profit=0.0,
			net_return_pct=price_pct,
			price_change_pct=price_pct,
		)
	buy_rate = effective_fee_rate(fees.buy_fee_pct, fees.vat_on_fees_pct)
	sell_rate = effective_fee_rate(fees.sell_fee_pct, fees.vat_on_fees_pct)
	buy_gross = shares * entry_price
	buy_fee = buy_gross * buy_rate
	buy_cost = buy_gross + buy_fee
	gross_sell = shares * exit_price
	sell_fee = gross_sell * sell_rate
	pre_tax = gross_sell - sell_fee - buy_cost
	tax = max(0.0, pre_tax) * (fees.capital_gains_tax_pct / 100.0)
	net_profit = pre_tax - tax
	net_pct = (net_profit / buy_cost) * 100.0 if buy_cost > 0 else 0.0
	return ProfitBreakdown(
		shares=shares,
		entry_price=entry_price,
		exit_price=exit_price,
		gross_proceeds=gross_sell,
		total_fees=buy_fee + sell_fee,
		tax_amount=tax,
		net_profit=net_profit,
		net_return_pct=net_pct,
		price_change_pct=price_pct,
	)
