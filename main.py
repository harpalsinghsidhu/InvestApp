import json
import os
import threading
from urllib.parse import quote 

import requests
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window 
from kivy.graphics import Color, Line 
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label 
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

Window.clearcolor = (0, 0, 0, 1)
Window.softinput_mode = "below_target"

START = 100000
ASSETS = {
    "Bitcoin": "BTC-INR", "Ethereum": "ETH-INR",
    "Nifty 50": "NIFTYBEES.NS", "Gold": "GOLDBEES.NS", "Silver": "SILVERBEES.NS",
    "Bank Nifty": "BANKBEES.NS", "Nifty Next 50": "JUNIORBEES.NS",
    "Sensex": "^BSESN",
}
WATCH = {"Sensex"}  # an index, not a fund: you can only watch it
URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
GREY = (0.09, 0.09, 0.09, 1)


def fmt(x):
    return "{:,.0f}".format(x)
    
    
def get(sym, rng):
    r = requests.get(URL + quote(sym), params={"range": rng, "interval": "1d"},
                     headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
    close = r.json()["chart"]["result"][0]["indicators"]["quote"][0]["close"]
    return [c for c in close if c is not None]
    
    
def series(sym, rng):
    """Daily closes, oldest first. Crypto falls back to USD price x dollar-rupee rate."""
    try:
        return get(sym, rng)
    except Exception:
        if not sym.endswith("-INR"):
            raise 
        rate = get("INR=X", "5d")[-1]
        return [p * rate for p in get(sym[:-3] + "USD", rng)]
        
        
class Chart(Widget):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.data = []
        self.bind(size=self.redraw, pos=self.redraw)
        
    def show(self, data):
        self.data = data 
        self.redraw()
        
    def redraw(self, *_):
        self.canvas.clear()
        d = self.data 
        if len(d) < 2:
            return 
        lo, hi = min(d), max(d)
        span = (hi - lo) or 1
        pts = []
        for i, v in enumerate(d):
            pts += [self.x + self.width * i / (len(d) - 1),
                    self.y + dp(4) + (self.height - dp(8)) * (v - lo) / span]
        with self.canvas:
            Color(*((0.3, 1, 0.5, 1) if d[-1] >= d[0] else (1, 0.3, 0.3, 1)))
            Line(points=pts, width=1.2)
            
            
class InvestApp(App):
    def build(self):
        self.path = os.path.join(self.user_data_dir, "invest.json")
        self.cash, self.hold, self.prices = START, {}, {}
        self.load()
        
        root = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        self.head = self.lab(root, 56, 16)
        self.spin = Spinner(text="Nifty 50", values=list(ASSETS), size_hint_y=None,
                            height=dp(48), background_normal="", background_color=GREY)
        self.spin.bind(text=lambda *_: self.pick())
        root.add_widget(self.spin)
        self.price = self.lab(root, 44, 22)
        self.chart = Chart()
        root.add_widget(self.chart)
        self.amt = TextInput(hint_text="Amount in Rs", input_filter="int", input_type="number",
                             multiline=False, size_hint_y=None, height=dp(48),
                             background_color=GREY, foreground_color=(1, 1, 1, 1),
                             hint_text_color=(0.5, 0.5, 0.5, 1))
        root.add_widget(self.amt)
        root.add_widget(self.row([("BUY", (1, 1, 1, 1), self.buy),
                                  ("SELL", (0.85, 0, 0, 1), self.sell)]))
        root.add_widget(self.row([("%dY ago" % y, (0.8, 0.8, 0.8, 1),
                                   lambda *_, y=y: self.past(y)) for y in (1, 2, 5 )]))
        self.out = self.lab(root, 64, 14)
        self.pf = self.lab(root, 90, 13)
        
        self.pick()
        self.refresh()
        threading.Thread(target=self.refresh_all, daemon=True).start()
        return root
        
    # ---- small UI helpers
    def lab(self, parent, h, fs):
        w = Label(size_hint_y=None, height=dp(h), font_size=dp(fs))
        parent.add_widget(w)
        return w
        
    def row(self, items):
        r = BoxLayout(size_hint_y=None, height=dp(54), spacing=dp(10))
        for text, color, fn in items:
            r.add_widget(Button(text=text, color=color, font_size=dp(18),
                                background_normal="", background_color=GREY, on_release=fn))
        return r
        
    # ---- prices (network work runs on a thread, UI updates via Clock)
    def pick(self):
        self.price.text = "loading..."
        threading.Thread(target=self.fetch_live, args=(self.spin.text,), daemon=True).start()
        
    def fetch_live(self, name):
        try:
            data = series(ASSETS[name], "1y")
        except Exception:
            data = None
        Clock.schedule_once(lambda dt: self.got(name, data))
        
    def got(self, name, data):
        if data:
            self.prices[name] = data[-1]
            self.save()
        if name == self.spin.text:
            p = self.prices.get(name)
            if data:
                self.price.text = "%s: Rs %s" % (name, "{:,.2f}".format(p))
            else:
                self.price.text = ("offline - last Rs %s" % "{:,.2f}".format(p)) if p \
                    else "no data - check internet"
            self.chart.show(data or [])
        self.refresh()
        
    def refresh_all(self):
        for name, sym in ASSETS.items():
            try:
                self.prices[name] = series(sym, "5d")[-1]
            except Exception:
                pass 
        Clock.schedule_once(lambda dt: self.refresh())
        
    # ---- trading
    def amount(self):
        try:
            return int(self.amt.text)
        except ValueError:
            return 0
            
    def buy(self, *_):
        n, a, p = self.spin.text, self.amount(), self.prices.get(self.spin.text)
        if n in WATCH:
            self.out.text = "%s is watch only" % n
        elif not p or a <= 0 or a > self.cash:
            self.out.text = "Enter an amount within your cash"
        else:
            self.cash -= a
            self.hold[n] = self.hold.get(n, 0) + a / p
            self.done("Bought Rs %s of %s" % (fmt(a), n))
            
    def sell(self, *_):
        n, a, p = self.spin.text, self.amount(), self.prices.get(self.spin.text)
        have = self.hold.get(n, 0)
        if not p or a <= 0 or a > have * p + 0.5:
            self.out.text = "You don't hold that much"
            return 
        units = min(a / p, have)
        self.cash += units * p
        self.hold[n] = have - units
        if self.hold[n] < 1e-9:
            del self.hold[n]
        self.done("Sold Rs %s of %s" % (fmt(units * p), n))
        
    def done(self, msg):
        self.out.text = msg
        self.amt.text = ""
        self.save()
        self.refresh()
        
    # ---- hindsight: what if I had invested N years ago?
    def past(self, y):
        n, a = self.spin.text, self.amount() or 10000
        self.out.text = "loading..."
        
        def work():
            d, msg = [], "no data - check internet"
            try:
                d = series(ASSETS[n], "%dy" % y)
                now, pct = a * d[-1] / d[0], (d[-1] / d[0] - 1) * 100
                msg = "Rs %s in %s, %d year(s) ago\nwould be Rs %s now (%+.1f%%)" % (
                    fmt(a), n, y, fmt(now), pct)
            except Exception:
                pass 
            Clock.schedule_once(lambda dt: self.shown(msg, d))
            
        threading.Thread(target=work, daemon=True).start()
        
    def shown(self, msg, d):
        self.out.text = msg
        if d:
            self.chart.show(d)
            
    # ---- portfolio + saving
    def refresh(self):
        val = sum(u * self.prices.get(n, 0) for n, u in self.hold.items())
        profit = self.cash + val - START
        self.head.text = "Cash Rs %s     Invested Rs %s\nProfit Rs %s (%+.1f%%)" % (
            fmt(self.cash), fmt(val), fmt(profit), profit / START * 100)
        self.pf.text = "\n".join(
            "%s: Rs %s" % (n, fmt(u * self.prices.get(n, 0))) for n, u in self.hold.items()
        ) or "No holdings yet"
        
    def save(self, *_):
        try:
            with open(self.path, "w") as f:
                json.dump({"cash": self.cash, "hold": dict(self.hold), 
                           "prices": dict(self.prices)}, f)
        except OSError:
            pass 
            
    def load(self):
        try:
            with open(self.path) as f:
                d = json.load(f)
            self.cash = d.get("cash", START)
            self.hold = d.get("hold", {})
            self.prices = d.get("prices", {})
        except (OSError, ValueError):
            pass 
            
    def on_stop(self):
        self.save()
        
        
if __name__ == "__main__":
    InvestApp().run()
    
