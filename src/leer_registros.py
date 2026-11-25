import json

with open("registros_latencia_costo.jsonl", encoding="utf-8") as f:
    for linea in f:
        r = json.loads(linea)
        tokens_entrada = r["tokens"]["input_tokens"] if r["tokens"] else None
        etapas = "  ".join(f"{e}={ms}ms" for e, ms in r["tiempos_ms"].items())
        print(f"k={r['k']}  input_tokens={tokens_entrada}  total={r['tiempo_total_ms']} ms  "
                f"[{etapas}]  {r['pregunta'][:35]}")