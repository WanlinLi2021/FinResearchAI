"""Canonical USD fields. Inputs are reviewed consolidated annual figures."""
TAGS=dict(revenue='RevenueFromContractWithCustomerExcludingAssessedTax|Revenues|SalesRevenueNet',
 gross='GrossProfit',cost='CostOfRevenue|CostOfGoodsAndServicesSold',
 operating='OperatingIncomeLoss',net='NetIncomeLoss',assets='Assets',liabilities='Liabilities',
 equity='StockholdersEquity',current_assets='AssetsCurrent',current_liabilities='LiabilitiesCurrent',
 cash='CashAndCashEquivalentsAtCarryingValue',ar='AccountsReceivableNetCurrent',inventory='InventoryNet',
 cfo='NetCashProvidedByUsedInOperatingActivities',capex='PaymentsToAcquirePropertyPlantAndEquipment',
 debt='LongTermDebtCurrent + LongTermDebtNoncurrent + ShortTermBorrowings (review scope)')
METRICS={'收入增长':'revenue / prior revenue − 1','毛利率':'gross / revenue',
 '营业利润率':'operating / revenue','ROE':'net / average equity',
 '流动比率':'current_assets / current_liabilities','有息债务权益比':'debt / equity',
 '自由现金流率':'(cfo − capex) / revenue','应计比率':'(net − cfo) / average assets'}
def metrics(t,b):
    def ratio(x,y):
        return x/y if y>0 else None
    growth=ratio(t['revenue'],b['revenue'])
    return dict(zip(METRICS,[None if growth is None else growth-1,
        ratio(t['gross'],t['revenue']),ratio(t['operating'],t['revenue']),
        ratio(t['net'],(t['equity']+b['equity'])/2),
        ratio(t['current_assets'],t['current_liabilities']),ratio(t['debt'],t['equity']),
        ratio(t['cfo']-t['capex'],t['revenue']),
        ratio(t['net']-t['cfo'],(t['assets']+b['assets'])/2)]))
