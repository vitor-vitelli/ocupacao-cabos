"""
Valida o motor Python contra os valores calculados pelo Excel nas planilhas legadas.
uso:  python validar_planilhas.py [pasta]
"""
import glob
import io
import os
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
from ocupacao.importar_xlsm import carregar
from ocupacao.motor import calcular_eletroduto, calcular_leito, comprimento_cabos, comprimento_circuito

TOL = 1e-6


def igual(a, b):
    if a in (None, "-", "") and b in (None, "-", ""):
        return True
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= TOL * max(1, abs(b))
    return str(a) == str(b)


MAP_LEITO = {332: "ocupacao_mm", 333: "camadas_necessarias", 334: "ocupacao_pct", 335: "st_ocupacao",
             337: "reserva_mm", 338: "reserva_pct", 339: "st_reserva", 341: "st_geral_ocupacao",
             346: "carga_kg_m", 347: "carga_pct", 348: "st_carga", 349: "reserva_perm_kg_m",
             350: "reserva_100_kg_m", 351: "reserva_carga_pct", 352: "st_reserva_carga", 354: "st_geral_carga",
             358: "vol_comb", 359: "vol_comb_pct", 360: "st_vol_comb", 362: "st_geral_vol"}
MAP_ELET = {332: "ocupacao_mm2", 333: "ocupacao_pct", 334: "st_ocupacao", 336: "reserva_mm2",
            337: "reserva_pct", 338: "st_reserva", 340: "status_final", 345: "carga_kg_m", 349: "vol_comb"}

pasta = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
total_ok = total_err = 0
for arq in sorted(glob.glob(os.path.join(pasta, "*.xlsm"))):
    proj = carregar(arq)
    ok = err = 0
    erros = []
    # cabos
    for c in proj.cabos:
        cache = next(v for (lin, tag), v in proj.cache_cabos.items() if tag == c.tag)
        calc = {"DC": c.d_condutor, "DD": c.d_externo, "DF": c.largura_mm, "DG": c.peso_kg_km, "DH": c.kg_m,
                "DI": c.vol_comb, "B": comprimento_circuito(c, proj.leitos), "C": comprimento_cabos(c, proj.leitos)}
        for k, v in calc.items():
            if igual(v, cache[k]):
                ok += 1
            else:
                err += 1; erros.append(f"cabo {c.tag} {k}: python={v!r} excel={cache[k]!r} {c.erro or ''}")
    # leitos
    for t, cache in zip(proj.leitos, proj.cache_leitos):
        r = calcular_leito(t, proj.premissas)
        for lin, attr in MAP_LEITO.items():
            if igual(getattr(r, attr), cache[lin]):
                ok += 1
            else:
                err += 1; erros.append(f"leito {t.nome} L{lin} {attr}: python={getattr(r, attr)!r} excel={cache[lin]!r}")
    # eletrodutos
    for e, cache in zip(proj.eletrodutos, proj.cache_eletrodutos):
        r = calcular_eletroduto(e, proj.premissas)
        for lin, attr in MAP_ELET.items():
            if igual(getattr(r, attr), cache[lin]):
                ok += 1
            else:
                err += 1; erros.append(f"eletroduto {e.nome} L{lin} {attr}: python={getattr(r, attr)!r} excel={cache[lin]!r}")

    total_ok += ok; total_err += err
    print(f"\n=== {os.path.basename(arq)}")
    print(f"    cabos={len(proj.cabos)} leitos={len(proj.leitos)} eletrodutos={len(proj.eletrodutos)} catálogo={len(proj.catalogo)}")
    print(f"    valores conferidos: {ok} iguais, {err} diferentes")
    for e in erros[:15]:
        print("     ✗", e)
    sem_cat = [c for c in proj.cabos if c.erro]
    if sem_cat:
        print(f"    cabos fora do catálogo: {len(sem_cat)} ->", ", ".join(f"{c.tag}" for c in sem_cat[:8]))
    if proj.divergencias_x:
        print(f"    X digitado ≠ rota (leitos): {len(proj.divergencias_x)} ->",
              "; ".join(f"{d[2]}@{d[1]} planilha={'X' if d[3] else '-'} rota={'X' if d[4] else '-'}" for d in proj.divergencias_x[:6]))

print(f"\nTOTAL: {total_ok} iguais, {total_err} diferentes")
