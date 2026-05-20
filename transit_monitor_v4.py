import requests
import time
import json
from datetime import datetime

URL_MIGRATED = "https://preserver.mytokenpocket.vip/v1/swap_market/sub_market_list"
URL_SECURITY = "https://preserver.mytokenpocket.vip/v1/token/token_security_thirdparty"
URL_TOKEN_INFO = "https://preserver.mytokenpocket.vip/v1/swap_market/token_tx_info"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36",
    "Referer": "https://swap.transit.finance/"
}

SCORE_MINIMO = 60
LIQUIDEZ_MINIMA = 8000
LIQUIDEZ_CAIDA_MAX = 0.35
VOLUMEN_1H_MINIMO = 3000
RATIO_BUYS_SELLS = 1.1
SUBIDA_MINIMA = 20             # 20% desde open_price
WALLETS_UNICAS_MIN = 15        # minimo 15 wallets distintas comprando
TX_PROMEDIO_MIN = 8            # promedio minimo $8 por transaccion
TIEMPO_MONITOREO = 7200        # 1 hora
INTERVALO_MONITOREO = 600      # revisar cada 10 min
INTERVALO_SCAN = 30

INICIO_TS = int(time.time())
en_seguimiento = {}

def ts():
    return datetime.now().strftime("%H:%M:%S")

def fetch_migrated():
    try:
        r = requests.get(URL_MIGRATED, headers=HEADERS, timeout=10, params={
            "class": "pump", "blockchain_id": 27, "status": 3, "period": "24h"
        })
        r.raise_for_status()
        tokens = r.json().get("data", [])
        return [t for t in tokens
                if t.get("pair_create_ts", 0) >= INICIO_TS
                and str(t.get("address", "")).endswith("pump")]
    except Exception as e:
        print(f"[{ts()}] Error scan: {e}")
        return []

def fetch_security(address):
    try:
        r = requests.get(URL_SECURITY, headers=HEADERS, timeout=10,
                        params={"address": address, "ns": "solana", "chain_id": 1})
        r.raise_for_status()
        data = r.json().get("data", [])
        for item in data:
            if item.get("source") == "certik":
                raw = json.loads(item.get("data", "{}"))
                return raw.get("skyknight_score", {}).get("score", 0)
        return 0
    except:
        return 0

def fetch_token_info(address, symbol):
    try:
        r = requests.get(URL_TOKEN_INFO, headers=HEADERS, timeout=10, params={
            "base_token": address, "blockchain_id": 27, "base_bl_symbol": symbol
        })
        r.raise_for_status()
        return r.json().get("data", {})
    except:
        return {}

def es_wash_trading(info):
    stat = info.get("token_stat_info", {})
    trading = stat.get("period_trading_info", {})
    addr_cnt = stat.get("period_tx_addr_cnt_info", {})

    h1 = trading.get("1h", {})
    buy_vol = h1.get("buy_vol", 0)
    sell_vol = h1.get("sell_vol", 0)
    buy_cnt = h1.get("buy_cnt", 1)
    sell_cnt = h1.get("sell_cnt", 0)
    wallets_compra = addr_cnt.get("1h_buy", 0)
    wallets_venta = addr_cnt.get("1h_sell", 0)

    # Sin ventas reales = honeypot o wash
    if sell_cnt == 0 or sell_vol < 10:
        return True, f"sin ventas reales (sell_vol=${sell_vol:.2f})"

    # Ventas son menos del 5% del volumen de compra = muy sospechoso
    if buy_vol > 0 and sell_vol / buy_vol < 0.05:
        return True, f"ventas en centavos vs compras (sell={sell_vol:.0f} buy={buy_vol:.0f})"

    # Pocas wallets vendiendo = no hay mercado real
    if wallets_venta < 3:
        return True, f"casi nadie puede vender: {wallets_venta} wallets"

    # Pocas wallets comprando = mercado falso
    if wallets_compra < WALLETS_UNICAS_MIN:
        return True, f"pocas wallets compradoras: {wallets_compra}"

    return False, ""

def alerta_final(token, score, info, open_price):
    address = token.get("address", "?")
    nombre = token.get("name", "?")
    symbol = token.get("symbol", "?")
    tick = info.get("tick_24h", [0])
    precio_actual = float(tick[0]) if tick else 0
    subida = ((precio_actual - open_price) / open_price * 100) if open_price > 0 else 0
    liquidez = float(info.get("liquidity", 0))
    holders = info.get("holder_count", 0)
    stat = info.get("token_stat_info", {}).get("period_trading_info", {})
    h1 = stat.get("1h", {})
    buy_1h = h1.get("buy_cnt", 0)
    sell_1h = h1.get("sell_cnt", 0)
    vol_1h = h1.get("buy_vol", 0) + h1.get("sell_vol", 0)

    print("\n" + "="*65)
    print(f"🚀 ALERTA — CANDIDATO TRANSIT - {ts()}")
    print(f"   Nombre:        {nombre} ({symbol})")
    print(f"   Address:       {address}")
    print(f"   Score CertiK:  {score:.1f}")
    print(f"   Subida:        +{subida:.1f}% desde open")
    print(f"   Liquidez:      ${liquidez:,.0f}")
    print(f"   Holders:       {holders}")
    print(f"   Vol 1h:        ${vol_1h:,.0f}")
    print(f"   Buys/Sells 1h: {buy_1h}/{sell_1h}")
    print(f"   Jupiter:       https://jup.ag/swap/SOL-{address}")
    print(f"   Pump.fun:      https://pump.fun/coin/{address}")
    print("="*65 + "\n")
    print("\a")

def revisar_seguimiento():
    ahora = int(time.time())
    terminados = []

    for address, data in list(en_seguimiento.items()):
        token = data["token"]
        symbol = token.get("symbol", "")
        nombre = token.get("name", "?")
        score = data["score"]
        open_price = data["open_price"]
        liquidez_inicial = data["liquidez_inicial"]
        inicio = data["inicio"]
        ultima_revision = data["ultima_revision"]

        if ahora - ultima_revision < INTERVALO_MONITOREO:
            continue

        en_seguimiento[address]["ultima_revision"] = ahora
        minutos = int((ahora - inicio) / 60)

        info = fetch_token_info(address, symbol)
        if not info:
            print(f"[{ts()}] {nombre} — sin datos, descartando")
            terminados.append(address)
            continue

        liquidez = float(info.get("liquidity", 0))
        stat = info.get("token_stat_info", {}).get("period_trading_info", {})
        h1 = stat.get("1h", {})
        buy_1h = h1.get("buy_cnt", 0)
        sell_1h = h1.get("sell_cnt", 1)
        vol_1h = h1.get("buy_vol", 0) + h1.get("sell_vol", 0)
        ratio = buy_1h / sell_1h if sell_1h > 0 else 0
        caida_liq = (liquidez_inicial - liquidez) / liquidez_inicial if liquidez_inicial > 0 else 0
        tick = info.get("tick_24h", [0])
        precio_actual = float(tick[0]) if tick else 0
        subida = ((precio_actual - open_price) / open_price * 100) if open_price > 0 else 0

        print(f"[{ts()}] {nombre} ({minutos}min) liq=${liquidez:,.0f} ratio={ratio:.1f} subida={subida:.0f}% vol1h=${vol_1h:,.0f}")

        # Descarte rapido por wash trading
        es_wash, razon = es_wash_trading(info)
        if es_wash:
            print(f"[{ts()}] {nombre} descartado — wash trading: {razon}\n")
            terminados.append(address)
            continue

        if liquidez < LIQUIDEZ_MINIMA:
            print(f"[{ts()}] {nombre} descartado — liquidez muerta ${liquidez:,.0f}\n")
            terminados.append(address)
            continue

        if caida_liq > LIQUIDEZ_CAIDA_MAX:
            print(f"[{ts()}] {nombre} descartado — liquidez cayó {caida_liq*100:.0f}%\n")
            terminados.append(address)
            continue

        if vol_1h < VOLUMEN_1H_MINIMO:
            print(f"[{ts()}] {nombre} descartado — volumen bajo ${vol_1h:,.0f}\n")
            terminados.append(address)
            continue

        # Al cumplir 1 hora
        if ahora - inicio >= TIEMPO_MONITOREO:
            if subida >= SUBIDA_MINIMA and ratio >= RATIO_BUYS_SELLS:
                alerta_final(token, score, info, open_price)
            else:
                print(f"[{ts()}] {nombre} no cumplió al final — subida={subida:.0f}% ratio={ratio:.1f}\n")
            terminados.append(address)

    for address in terminados:
        en_seguimiento.pop(address, None)

def main():
    conocidos = set()
    print(f"[{ts()}] Monitor Transit v3 iniciado.")
    print(f"[{ts()}] Score>{SCORE_MINIMO} | 1h monitoreo | liq>${LIQUIDEZ_MINIMA:,} | ratio>{RATIO_BUYS_SELLS} | subida>{SUBIDA_MINIMA}% | wallets>{WALLETS_UNICAS_MIN}\n")

    while True:
        if en_seguimiento:
            revisar_seguimiento()

        tokens = fetch_migrated()
        addresses_actuales = {t.get("address") for t in tokens if t.get("address")}
        nuevos = addresses_actuales - conocidos

        if nuevos:
            for address in nuevos:
                token = next((t for t in tokens if t.get("address") == address), {})
                nombre = token.get("name", "?")
                symbol = token.get("symbol", "?")

                print(f"[{ts()}] Nuevo migrado: {nombre} ({address})")
                score = fetch_security(address)

                if score < SCORE_MINIMO:
                    print(f"[{ts()}] Descartado — score: {score:.1f}\n")
                    conocidos.add(address)
                    continue

                info = fetch_token_info(address, symbol)
                open_price = float(info.get("open_price_usd", 0)) if info else 0
                liquidez_inicial = float(info.get("liquidity", token.get("liquidity", 0)))

                # Descarte inmediato por wash trading
                es_wash, razon = es_wash_trading(info)
                if es_wash:
                    print(f"[{ts()}] Descartado al toque — wash trading: {razon}\n")
                    conocidos.add(address)
                    continue

                print(f"[{ts()}] ✅ Score {score:.1f} — Monitoreando 1h | open=${open_price:.8f} liq=${liquidez_inicial:,.0f}\n")
                en_seguimiento[address] = {
                    "token": token, "score": score,
                    "open_price": open_price,
                    "liquidez_inicial": liquidez_inicial,
                    "inicio": int(time.time()),
                    "ultima_revision": int(time.time())
                }

            conocidos |= nuevos
        else:
            seg = len(en_seguimiento)
            print(f"[{ts()}] Sin nuevos. En seguimiento: {seg}")

        time.sleep(INTERVALO_SCAN)

if __name__ == "__main__":
    main()
# patch applied
