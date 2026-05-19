import requests
import time
from datetime import datetime

URL = "https://preserver.mytokenpocket.vip/v1/swap/token_list"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36",
    "Referer": "https://swap.transit.finance/"
}

INTERVALO = 30  # segundos

conocidos = set()
primera_vez = True

def fetch_tokens():
    try:
        r = requests.get(URL, headers=HEADERS, timeout=10)
        r.raise_for_status()
        data = r.json()
        # Solo tokens de Solana (blockchain_id=27) que terminen en pump/bonk/moon (memecoins nuevas)
        tokens = [t for t in data.get("data", []) if t.get("blockchain_id") == 27]
        return tokens
    except Exception as e:
        print(f"[{ts()}] Error: {e}")
        return []

def ts():
    return datetime.now().strftime("%H:%M:%S")

def alerta(token):
    nombre = token.get("symbol", "?")
    address = token.get("address", "?")
    create_time = token.get("create_time", "?")
    token_id = token.get("token_id", "?")

    print("\n" + "="*60)
    print(f"🚨 NUEVO TOKEN EN TOKENPOCKET/TRANSIT - {ts()}")
    print(f"   Nombre:      {nombre}")
    print(f"   Address:     {address}")
    print(f"   Agregado:    {create_time}")
    print(f"   Jupiter:     https://jup.ag/swap/SOL-{address}")
    print(f"   Transit:     https://swap.transit.finance/")
    print(f"   Pump.fun:    https://pump.fun/coin/{address}")
    print("="*60 + "\n")
    print("\a")

def main():
    global primera_vez, conocidos

    print(f"[{ts()}] Monitor token_list iniciado. Intervalo: {INTERVALO}s")
    print(f"[{ts()}] Monitoreando tokens Solana en TokenPocket/Transit...\n")

    while True:
        tokens = fetch_tokens()

        if not tokens:
            time.sleep(INTERVALO)
            continue

        ids_actuales = {t.get("token_id") for t in tokens if t.get("token_id")}

        if primera_vez:
            conocidos = ids_actuales
            print(f"[{ts()}] Primera carga OK: {len(conocidos)} tokens Solana registrados.")
            print(f"[{ts()}] Alertará cuando aparezca uno NUEVO.\n")
            primera_vez = False
        else:
            nuevos_ids = ids_actuales - conocidos
            if nuevos_ids:
                for tid in nuevos_ids:
                    token = next((t for t in tokens if t.get("token_id") == tid), {})
                    alerta(token)
                conocidos |= nuevos_ids
            else:
                print(f"[{ts()}] Sin cambios. Tokens monitoreados: {len(conocidos)}")

        time.sleep(INTERVALO)

if __name__ == "__main__":
    main()
