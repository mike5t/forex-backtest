# Translating Pine Script to this harness

This is the working reference for turning a TradingView strategy into a
`backtesting.py` strategy that the walk-forward runner can test. The template file
[`docs/template_strategy.py`](template_strategy.py) is a runnable starting point; copy
it into `src/fbt/strategies/`, rename the class, and translate the Pine body into
`init` and `next_bar`.

The harness is deliberately *not* a Pine interpreter. Every translation is a small
amount of Python that you can read and audit, and anything that cannot be reproduced
faithfully is disclosed at the end of this document rather than silently
approximated.

## 1. The shape of a translation

| Pine | Harness |
|---|---|
| `//@version=5` preamble and `strategy(...)` declaration | class attributes and the run config (see §4) |
| `input.*(...)` | class attributes, with optimiser ranges in `PARAM_RANGES` |
| `ta.*` calls anywhere in the script | computed once in `init()` with `self.I(...)`, read in `next_bar` |
| statements that run on every bar | `next_bar(self)` |
| `var`/`varip` state carried between bars | instance attributes initialised in `init()` |
| plotting (`plot`, `plotshape`, `bgcolor`) | not needed; use the notebook for diagnostics |

Pine's execution model is: indicators update, then the script's per-bar block runs,
then the broker fills orders. The harness keeps exactly that order:

```python
class MyStrategy(PineStrategy):
    PARAM_RANGES = {"length": [10, 20, 30]}

    def init(self):
        self.ema = self.I(ta.ema, self.data.Close, self.length)

    def next_bar(self):
        if self.data.Close[-1] > self.ema[-1] and not self.position:
            self.entry_long(sl=self.data.Close[-1] - self.pips(20))
```

`self.data.Close[-1]` is the just-closed bar, i.e. Pine's `close` on the current bar.
`self.data.Close[-2]` is `close[1]`. Indicator arrays (`self.ema`) work the same way.
They are full historical arrays whose visible length grows with the backtest, so
`self.ema[-1]` is `ema` on the current bar.

## 2. `input.*` to parameters

Every optimisable input becomes a class attribute with a plain default, and its search
range goes into `PARAM_RANGES`:

| Pine | Harness |
|---|---|
| `length = input.int(20, "Length", minval=1)` | `length: int = 20` and `PARAM_RANGES = {"length": [10, 20, 30]}` |
| `mult = input.float(2.0, "Mult", step=0.1)` | `mult: float = 2.0` with float values in the range |
| `useFilter = input.bool(true, "Filter")` | `use_filter: bool = True`; not optimised |
| `src = input.source(close, "Source")` | no attribute: pass `self.data.Close` where the source is used |
| `tf = input.timeframe("60", "TF")` | not supported; run the harness on that timeframe instead (§8) |
| `sess = input.session("0800-1600", "Session")` | `self.in_session("08:00", "16:00")` |
| `input.string`, `input.color` | plain Python values; colour has no meaning here |

`backtesting.py` requires that every name passed to `optimize()` already exists as a
class attribute. If you forget one it fails immediately with a clear message. The
walk-forward runner takes the ranges from `PARAM_RANGES` and passes them to
`Backtest.optimize`, so only the parameters listed there are searched; everything
else stays fixed.

Keep ranges small. A 4-week training block with a 5x5x4 grid already runs 100
backtests per window; the point of walk-forward is honest validation, not finding the
single best combination in a huge space.

## 3. `ta.*` to `fbt.indicators`

All functions accept either a pandas `Series` or the numpy arrays that
`backtesting.py` exposes as `self.data.*`.

| Pine | Harness (`from fbt import indicators as ta`) | Notes |
|---|---|---|
| `ta.sma(src, n)` | `ta.sma(src, n)` | exact |
| `ta.ema(src, n)` | `ta.ema(src, n)` | `alpha = 2/(n+1)`, first value as seed; exact after warmup |
| `ta.rma(src, n)` | `ta.rma(src, n)` | Wilder smoothing; seeds on the SMA, `NaN` for the first `n-1` bars, as in Pine |
| `ta.wma(src, n)` | `ta.wma(src, n)` | exact |
| `ta.rsi(src, n)` | `ta.rsi(src, n)` | `100 - 100/(1 + rma(gain)/rma(loss))`; 100 when there are no losses |
| `ta.tr` / `ta.tr(true)` | `ta.true_range(high, low, close)` | first bar uses `high-low`, as Pine's `true` argument does |
| `ta.atr(n)` | `ta.atr(high, low, close, n)` | `rma(tr(true), n)`; first value at bar `n-1` |
| `ta.stdev(src, n)` | `ta.stdev(src, n)` | population standard deviation (`ddof=0`); pandas defaults to `ddof=1` |
| `ta.highest(src, n)` | `ta.highest(src, n)` | exact |
| `ta.lowest(src, n)` | `ta.lowest(src, n)` | exact |
| `ta.change(src, n)` | `ta.change(src, n)` | exact |
| `ta.roc(src, n)` | `ta.roc(src, n)` | exact |
| `ta.crossover(a, b)` | `ta.crossover(a, b)` | also available as `self.crossover(a, b)` |
| `ta.crossunder(a, b)` | `ta.crossunder(a, b)` | also available as `self.crossunder(a, b)` |
| `ta.barssince(cond)` | `ta.barssince(cond)` | `NaN` before the first true |
| `ta.cum(x)` | `pd.Series(x).cumsum().to_numpy()` | use plain pandas |
| `ta.macd`, `ta.bb`, `ta.supertrend`, `ta.pivothigh`, … | **not provided** | write the formula in `init()` with pandas; disclose the source of the formula |

The indicator helpers on `PineStrategy` are thin wrappers that also register the
result with `self.I`, which is what makes them available per bar:

```python
self.ema_fast = self.I(ta.ema, self.data.Close, self.fast, name="EMA(fast)")
self.atr = self.atr(14)          # helper form: self.I(ta.atr, high, low, close, 14)
```

Anything not in the table can be built from pandas and wrapped the same way:

```python
def init(self):
    close = pd.Series(self.data.Close)
    macd = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    self.macd = self.I(lambda: macd.to_numpy(), name="MACD")
```

### `na`, `nz`, and warmup

Pine's `na` is `NaN` (or `None` in backtesting's order helpers). Use
`np.isnan(value)` and `pd.Series.fillna` / `nz = value if not isnan else fallback`.
Indicators are `NaN` during warmup, so guard before comparing:

```python
if np.isnan(self.ema[-1]):
    return
```

The runner also supplies warmup bars before each training/validation block, so by the
time a block is measured the indicators are fully formed.

### Look-ahead hazards

Everything here is causal by construction: `[-1]` is the current closed bar and the
indicator array is only visible up to that bar. The one place look-ahead enters is if
you compute an indicator, shift it the wrong way, or use a full-frame statistic (for
example the mean of the whole series) in `init`. Do not do that; the training and
validation blocks would then see each other.

## 4. `strategy.*` to the harness

| Pine | Harness |
|---|---|
| `strategy.entry("Long", strategy.long)` | `self.entry_long(tag="Long")` |
| `strategy.entry(long/..., qty=2)` | `self.entry_long(lots=2)` (quantity is in lots) |
| `strategy.entry(..., stop=price)` | `self.entry_long(stop=price)` |
| `strategy.entry(..., limit=price)` | `self.entry_long(limit=price)` |
| `strategy.exit(..., stop=price)` | `self.entry_long(sl=price)` or `self.exit_long(stop=price)` |
| `strategy.exit(..., limit=price)` | `self.entry_long(tp=price)` or `self.exit_long(limit=price)` |
| `strategy.exit(..., trail_points=…, trail_offset=…)` | `self.entry_long(trail_pips=…)`; see the caveat below |
| `strategy.exit(..., qty_percent=50)` | `self.exit_long(qty_percent=50)` |
| `strategy.close("Long")` | `self.close_position()` |
| `strategy.close_all()` | `self.close_position()` |
| `strategy.cancel_all()` | `self.cancel_all()` |
| `strategy.pyramiding = 2` | `pyramiding = 2` class attribute |
| `strategy.position_size` | `self.position.size` (units; divide by contract size for lots) |
| `strategy.position_avg_price` | `self.position.trades[-1].entry_price` (single position) |
| `strategy.equity` | `self.equity` |
| `strategy.opentrades` | `len(self.trades)` |
| `strategy.closedtrades` | `len(self.closed_trades)` |
| `strategy.grossprofit`, `strategy.netprofit` | available in the results/report, not inside `next_bar` |
| `strategy.commission.*`, `strategy.slippage`, `initial_capital`, `currency`, `margin_long/short` | `fbt.costs.Costs` and the run config (§5) |
| `strategy.risk.max_intraday_loss(...)` etc. | not implemented; use a guard in `next_bar` and disclose it |

### Entry/exit helper signatures

```python
self.entry_long(*, lots=None, units=None, stop=None, limit=None,
                sl=None, tp=None, trail_pips=None, tag="")
self.entry_short(...)              # same arguments

self.exit_long(*, stop=None, limit=None, trail_pips=None, qty_percent=100)
self.exit_short(...)

self.close_position(qty_percent=100)
self.cancel_all()
self.in_session("08:00", "16:00", days=None)
self.pips(20)                      # 20 pips as a price distance
```

`stop`/`limit` are *entry* prices, like Pine's `strategy.entry`. `sl`/`tp` are
*protective exit* prices, like `strategy.exit`. If no `lots` or `units` is given, the
run's sizing model decides (fixed lots or fixed risk, §5).

### Reversals, pyramiding, and `when`

`backtesting.py` runs with `exclusive_orders=True` here. With `pyramiding = 0` (the
default) an entry in the opposite direction closes the existing trade and opens the
new one on the same fill, which is Pine's reversal behaviour. Additional entries in
the *same* direction are ignored unless `pyramiding` is raised. Pine's `when=`
argument has no direct equivalent; wrap the helper in an `if`.

### Trailing stops: the one semantic difference

Pine's `trail_points` is a profit level (in ticks/points) at which the trail starts,
and `trail_offset` is the distance behind that level. The harness's
`trail_pips` is a single distance behind the best price since entry: it starts
trailing immediately, and no `trail_points` activation threshold is modelled. If the
Pine script uses both arguments, translate the activation threshold explicitly:

```python
def next_bar(self):
    trade = self.position.trades[-1] if self.position else None
    if trade:
        activation = trade.entry_price + self.pips(30)   # trail_points
        if self.data.High[-1] >= activation:
            self.set_trailing_stop(20)                   # trail_offset
```

This is disclosed here because it changes results; it is not silently approximated.

### Alerts

`alertcondition` and `alert()` are TradingView notifications. They have no meaning in a
backtest, and the harness does not pretend they do. The faithful translation is to
record the condition so the same bar can be inspected later:

```python
class MyStrategy(PineStrategy):
    def init(self):
        self.signal_log: list[tuple[pd.Timestamp, str]] = []

    def next_bar(self):
        if condition:
            self.signal_log.append((self.now, "long_setup"))
```

After the run, the instance is available as `result._strategy` (for a single
backtest) or in each window's `WindowResult`; the notebook shows how to collect these
into a CSV if the captain wants an alert history to compare with TradingView.

## 5. Costs, sizing, and the `strategy(...)` declaration

The Pine declaration maps onto `fbt.costs.Costs` and the runner config:

| Pine | Harness |
|---|---|
| `initial_capital=10000` | `Costs(initial_cash=10000)` / `--cash` |
| `currency=currency.USD` | account currency is the pair's quote currency (USD for GBPUSD, JPY for USDJPY) |
| `commission_type=strategy.commission.cash_per_contract`, `commission_value=…` | `Costs(commission_per_lot=…)` (round turn) |
| `commission_type=strategy.commission.percent`, `commission_value=0.01` | `Costs(commission_pct=0.0001)`: the fraction is charged per side on the filled order's value |
| `slippage=…` | `Costs(slippage_pips=…)` |
| `margin_long=…`, `margin_short=…` | `Costs(leverage=…)`; a single margin for both sides |
| `default_qty_type=strategy.fixed`, `default_qty_value=1` | `Costs(sizing="fixed_lots", lots=1)` |
| `default_qty_type=strategy.percent_of_equity` | approximate with `fixed_risk` + a stop; see below |
| strategy spread | `Costs(spread_pips=…)` (Pine has no spread setting; the broker applies it) |
| `process_orders_on_close=true` | `Costs(trade_on_close=True)`; without it fills happen on the next open |

Fixed-risk sizing risks a fixed fraction of equity against the protective stop:

```python
costs = Costs(spread_pips=0.7, sizing="fixed_risk", risk_pct=0.005)
self.entry_long(sl=price - self.pips(20))   # stop is required
```

The harness converts pips and lots with the pair's contract size (`fbt.data.PairSpec`):
100,000 units per lot, 0.0001 per pip on GBPUSD and 0.01 on USDJPY.

## 6. Sessions and the broker clock

The exports are IC Markets server time, which is GMT+2 in winter and GMT+3 in summer.
The resampler does not guess the DST state of each historical bar; it treats the
timestamps as recorded and says so in the report.

* `time(timeframe, session)` becomes `self.in_session("08:00", "16:00")`. The window
  is in the data's clock. For a London-session strategy on a summer export, London
  08:00 is 10:00 or 11:00 server time; state which offset you used in the strategy
  docstring, or translate the strategy to a London-session run instead.
* The trading week is cut at the weekend by the resampler, not by deleting Sunday
  bars. IC Markets opens at 22:00/23:00 *Sunday* server time depending on DST, so a
  "weekdays only" filter would silently drop the first hour of the week.
* `Session(start=..., end=..., days=...)` supports wrapping windows
  (`"22:00"` to `"02:00"`) and day-of-week restrictions.

## 7. Execution semantics

* **Market orders fill on the next bar's open**, matching Pine's default
  `process_orders_on_close=false`. A script that declares
  `process_orders_on_close=true` is reproduced with `Costs(trade_on_close=True)`, which
  fills at the signal bar's close and still first evaluates the bracket on the next
  bar. `self.entry_long()` called from `next_bar` does not fill at the close you just
  saw unless that option is set.
* **Stop and limit entries** are checked inside the following bars, with the usual
  backtesting.py gap handling.
* **Brackets**: `sl`/`tp` are attached when the entry fills and become OCO orders.
  If a bar's range covers both the stop and the target, backtesting.py warns that the
  intrabar path is ambiguous and defers one of them. Treat such warnings as a data
  quality signal; the harness suppresses the warning text but the ambiguity remains.
* **No partial fills, no financing/swap, no tick-level execution, constant spread.**
  These are disclosed approximations, not modelled effects.

## 8. What cannot be reproduced faithfully

Disclose these in the strategy module's docstring if the Pine script uses them:

1. **`request.security()` and any higher-timeframe data.** Repainting and
   `barmerge.lookahead_on` have no faithful equivalent. The correct translation is to
   run the harness at the higher timeframe, or to pre-join a causal (already shifted)
   higher-timeframe series and accept that it is an approximation. Never use a
   lookahead merge.
2. **`barmerge.lookahead_on`, `security` calls inside loops, `request.financial`.**
   Not supported.
3. **`ta.*` functions not listed in §3.** Translate the published formula by hand and
   cite it. Do not substitute a similar indicator.
4. **`varip` tick-level state, arrays, matrices, objects, and `for` loops over history
   inside `next_bar`.** State is possible (`self.foo = ...` in `init` then update in
   `next_bar`), but loops that look back over hundreds of bars make the backtest very
   slow and are often better expressed as a pandas column computed in `init`.
5. **`strategy.exit(trail_points=…, trail_offset=… )` activation semantics.** The
   harness trails from the best price immediately; add the activation guard shown in
   §4 if the Pine script uses `trail_points`.
6. **`qty_percent` with several open trades or pyramiding.** Partial closes work per
   trade, but Pine's exact allocation order may differ. With the default
   `exclusive_orders=True` and one position there is no difference.
7. **OCA groups, `strategy.cancel` on a specific id, order ids.** Only "cancel all"
   and one-position-at-a-time behaviour are modelled.
8. **`calc_on_order_fills=true`, `calc_on_every_tick=true`.** Both change when a fill
   is evaluated. `process_orders_on_close=true` *is* supported: set
   `Costs(trade_on_close=True)` and market orders fill at the signal bar's close, the
   same as Pine. Without that option the harness fills on the next bar's open (Pine's
   default) and evaluates stops and targets intrabar.
9. **`strategy.risk.*` rules** (max intraday loss, max position size, etc.) and
   **`strategy.percent_of_equity` sizing with no stop** (fixed-risk needs a stop).
10. **Commission models other than a fixed round-turn per lot**, tiered/negative
    commissions, financing/swap, and currency conversion beyond the pair's quote
    currency.
11. **Alerts, webhooks, and UI output.** See the signal-log pattern in §4.
12. **Pine's `na` propagation through comparisons** (for example `close[1] > x` is
   `na`, not `false`, on the first bar). Guard with `np.isnan` where the difference
   could matter.
13. **TradingView's own statistics** are not reproduced; the harness reports its own
   definitions (documented in `fbt.metrics`) and the degradation measure.

## 9. Translation checklist

1. Copy `docs/template_strategy.py` to `src/fbt/strategies/<name>.py` and rename the
   class.
2. Port every `input.*` to a class attribute; list only the parameters you actually
   want optimised in `PARAM_RANGES`.
3. Port every `ta.*` call into `init()` with `self.I(...)`; replace unsupported ones
   with an explicit formula and cite it.
4. Port the per-bar logic into `next_bar`; use `entry_long`/`entry_short` and the
   matching `sl`/`tp`/`trail_pips`.
5. Add a session filter to the run (`fbt.data.Session`) or to `next_bar`
   (`self.in_session`) if the Pine script has one. State the clock.
6. Add the strategy to `src/fbt/strategies/__init__.py`.
7. Run `python scripts/run_proof.py --pair GBPUSD` with the strategy selected (or the
   notebook), inspect the degradation, and read the disclosures above against the
   original script.
8. Record any approximation in the strategy module docstring. A disclosed
   approximation is acceptable; a silent one is not.
