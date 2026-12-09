"""
Motor de cálculo de ocupação de leitos e eletrodutos.

Reimplementação 1:1 das fórmulas das planilhas "P24082 - OCUPAÇÃO *.xlsm"
(abas MemoriaLeitos e MemoriaEletrodutos). Cada função indica a célula de
origem. Onde a planilha tem um comportamento questionável, ele é reproduzido
fielmente e marcado com  # [OBS-n]  (ver docs/ENGENHARIA_REVERSA.md).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Optional

PI = 3.1416  # a planilha usa 3.1416, não math.pi


# --------------------------------------------------------------------------
# Premissas gerais (MemoriaLeitos!D2,F2,H2,J2 e MemoriaEletrodutos!D2)
# --------------------------------------------------------------------------
@dataclass
class Premissas:
    reserva_leito: float = 0.20        # MemoriaLeitos!D2   percentual reserva
    camadas: float = 1                 # MemoriaLeitos!F2   nº de camadas permitido
    kg_m_100mm: float = 10             # MemoriaLeitos!H2   carga admissível kg/m por 100 mm de largura
    vol_comb_max: float = 3            # MemoriaLeitos!J2   dm³/m
    reserva_eletroduto: float = 0.40   # MemoriaEletrodutos!D2
    # "legado"   -> idêntico às planilhas (padrão)
    # "corrigido" -> corrige OBS-3 (override de carga na reserva) e OBS-5 (limites NBR 5410 em eletrodutos)
    modo: str = "legado"
    # carga com reserva: "cabos" -> N-1997 9.1.3: a seção reserva do projeto (reserva × largura × camadas)
    #   cheia de cabos com o mesmo peso por mm de largura dos cabos do trecho;
    # "exigida" -> soma a carga da reserva exigida (ex.: 20 % da capacidade);
    # "livre" -> soma a carga de toda a largura livre (regra das planilhas)
    carga_reserva: str = "exigida"


# NBR 5410 6.2.11.1.6 — taxa máxima de ocupação de eletrodutos (modo corrigido)
def limite_nbr5410(qtd_cabos: float) -> float:
    if qtd_cabos <= 1:
        return 0.53
    if qtd_cabos == 2:
        return 0.31
    return 0.40


# --------------------------------------------------------------------------
# Catálogo (Tabela1 = MemoriaLeitos!D1000:M1470)
# --------------------------------------------------------------------------
@dataclass
class ItemCatalogo:
    codigo: str            # ex.: "BT-1x4x2,5"
    d_condutor: float      # coluna 5 (H) Diâmetro nominal condutor [mm]
    d_externo: float       # coluna 8 (K) Diâmetro nominal externo [mm]
    peso_kg_km: float      # coluna 9 (L) Peso [kg/km]
    marca: str = ""        # fabricante (vazio = tabela das planilhas)
    referencia: str = ""   # linha do produto, ex.: "SINTENAX CTL FLEX"
    padrao: bool = False   # entre itens do mesmo código, o usado quando o cabo não escolhe referência
    tensao: str = ""       # tensão de isolamento, ex.: "0,6/1kV", "450/750V"

    @property
    def rotulo(self) -> str:
        return " ".join(x for x in (self.marca, self.referencia) if x) or "Planilha (legado)"


def _num_br(v) -> str:
    """Formata número como o Excel pt-BR concatena: 2.5 -> '2,5', 4.0 -> '4'."""
    if v is None:
        return ""   # formação incompleta: a chave não acha item no catálogo (e o cabo fica com erro)
    if isinstance(v, str):
        return v.strip().replace(".", ",")
    if float(v).is_integer():
        return str(int(v))
    return repr(float(v)).replace(".", ",")


def chave_catalogo(aplicacao: str, n_condutores, secao) -> str:
    """=CY&"-1x"&DB&"x"&CZ  (VLOOKUP é case-insensitive -> normalizamos em upper)."""
    return f"{aplicacao}-1x{_num_br(n_condutores)}x{_num_br(secao)}".upper()


def _norm_ref(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().upper()


def tensao_volts(t) -> float:
    """'0,6/1kV' -> 1000 ; '450/750V' -> 750 ; '8,7/15 kV' -> 15000 ; '' -> 0 (a maior tensão do texto)."""
    m = re.search(r"([\d.,]+)\s*(k?V)\s*$", str(t or "").strip(), flags=re.IGNORECASE)
    if not m:
        return 0.0
    try:
        v = float(m.group(1).replace(",", "."))
    except ValueError:
        return 0.0
    return v * (1000 if m.group(2).lower().startswith("k") else 1)


def norm_tensao(t) -> str:
    """'0,6/1 kV' == '0,6/1kV' == '0.6/1KV'"""
    return re.sub(r"\s+", "", str(t or "")).replace(".", ",").upper()


class Catalogo:
    """Vários itens podem ter o mesmo código (marcas/referências diferentes).
    Escolha: referência pedida pelo cabo > (com tensão do cabo: só itens de fabricante dessa tensão) >
      item marcado como padrão >
      preferir_fabricante=True: 1º item de fabricante na ordem do catálogo (a tensão NÃO é suposta: se houver
      mais de uma, o cabo é marcado como "tensão não definida");
      sem item de fabricante, ou preferir_fabricante=False: 1º item das planilhas (sem marca, como o VLOOKUP)
    > 1º item.
    pref_inst: tipo de blindagem preferido para instrumentação ("TA" ou "ITA", 2ª palavra da referência
    "INSTRUMENTAÇÃO ITA ..."); sem item desse tipo na formação, vale a regra acima."""

    def __init__(self, itens: list[ItemCatalogo], preferir_fabricante: bool = True, pref_inst: str = ""):
        self.preferir_fabricante = preferir_fabricante
        self.pref_inst = str(pref_inst or "").upper().strip()
        self._idx: dict[str, list[ItemCatalogo]] = {}
        for it in itens:
            self._idx.setdefault(it.codigo.upper(), []).append(it)

    def opcoes(self, chave: str) -> list[ItemCatalogo]:
        return self._idx.get(chave.upper(), [])

    def tensoes(self, chave: str) -> list[str]:
        """Tensões de isolamento dos itens de fabricante de um código (sem repetir, da maior para a menor)."""
        vistos = {}
        for it in self.opcoes(chave):
            if it.marca and it.tensao:
                vistos.setdefault(norm_tensao(it.tensao), it.tensao)
        return sorted(vistos.values(), key=lambda t: -tensao_volts(t))

    def buscar(self, aplicacao, n_condutores, secao, referencia: str = "", tensao: str = "") -> Optional[ItemCatalogo]:
        its = self.opcoes(chave_catalogo(aplicacao, n_condutores, secao))
        if not its:
            return None
        if referencia:
            r = _norm_ref(referencia)
            for it in its:
                if r in (_norm_ref(it.rotulo), _norm_ref(it.referencia)):
                    return it
            return None
        if tensao:
            da_tensao = [it for it in its if it.marca and norm_tensao(it.tensao) == norm_tensao(tensao)]
            if da_tensao:
                its = da_tensao
            elif any(it.marca for it in its):
                return None   # o fabricante tem essa formação, mas em outra tensão
            # nenhum fabricante tem essa formação: usa a tabela das planilhas (sem tensão informada)
        padrao = next((it for it in its if it.padrao), None)
        if padrao:
            return padrao
        fab = [it for it in its if it.marca]
        if self.preferir_fabricante and fab:
            if self.pref_inst and str(aplicacao or "").upper().startswith("INST"):
                pref = next((it for it in fab if (it.referencia.upper().split() + ["", ""])[1] == self.pref_inst), None)
                if pref:
                    return pref
            return fab[0]
        return next((it for it in its if not it.marca), its[0])   # tabela das planilhas

    def __len__(self):
        return sum(len(v) for v in self._idx.values())


# --------------------------------------------------------------------------
# Cabo (MemoriaLeitos!CX:DJ, linhas 12..326)
# --------------------------------------------------------------------------
@dataclass
class Cabo:
    tag: str                 # CX
    aplicacao: str           # CY  MT8,7/15 | MTAL.. | BT | CT | CTBL | INST(P) | INST(T) | UTP
    secao: object            # CZ  mm²
    n_cabos: float           # DA  nº de cabos do circuito
    n_condutores: float      # DB  nº condutores (força/controle) ou pares/ternas (inst.)
    montagem: str            # DE  'T' trifólio | 'L' linear
    rota: str = ""           # DJ  lista de trechos separados por ", " / "; "
    referencia: str = ""     # marca/referência escolhida no catálogo (vazio = padrão)
    tensao: str = ""         # tensão de isolamento pedida (ex.: "0,6/1kV"); vazio = não definida
    # valores do catálogo (preenchidos por resolver())
    d_condutor: Optional[float] = None   # DC
    d_externo: Optional[float] = None    # DD
    peso_kg_km: Optional[float] = None   # DG
    erro: Optional[str] = None
    item: Optional[ItemCatalogo] = None   # item do catálogo usado

    def resolver(self, cat: Catalogo):
        chave = chave_catalogo(self.aplicacao, self.n_condutores, self.secao)
        it = cat.buscar(self.aplicacao, self.n_condutores, self.secao, self.referencia, self.tensao)
        if it is None:
            if self.referencia and cat.opcoes(chave):
                self.erro = f"Referência '{self.referencia}' não existe no catálogo para {chave}"
            elif self.tensao and cat.opcoes(chave):
                self.erro = f"Não há {chave} de {self.tensao} no catálogo" + \
                    (f" (há: {', '.join(cat.tensoes(chave))})" if cat.tensoes(chave) else "")
            else:
                self.erro = f"Cabo não encontrado no catálogo: {chave}"
            return
        self.item = it
        self.d_condutor, self.d_externo, self.peso_kg_km = it.d_condutor, it.d_externo, it.peso_kg_km

    # DF  largura total utilizada para acondicionamento [mm]
    @property
    def largura_mm(self) -> Optional[float]:
        if self.d_externo is None:
            return None
        fator_mt = 2 if str(self.aplicacao)[:2].upper() == "MT" else 1   # espaçamento de 1 diâmetro entre circuitos MT
        n, d = self.n_cabos, self.d_externo
        m = str(self.montagem).upper()
        if m == "T":
            base = (n - n / 3) * d if n != 1 else n * d                   # trifólio: 3 cabos ocupam 2 diâmetros
        elif m == "L":
            base = n * d
        else:
            return None
        return base * fator_mt

    # DH  kg/m total do circuito
    @property
    def kg_m(self) -> Optional[float]:
        if self.peso_kg_km is None:
            return None
        return self.n_cabos * self.peso_kg_km / 1000

    # DI  volume de material combustível [dm³/m]
    @property
    def vol_comb(self) -> Optional[float]:
        if self.d_externo is None or self.d_condutor is None:
            return None
        ap = str(self.aplicacao).upper()
        k = self.n_condutores * 2 if ap in ("INST(P)", "UTP") else self.n_condutores * 3 if ap == "INST(T)" else self.n_condutores
        area_mm2 = PI * (self.d_externo / 2) ** 2 - PI * (self.d_condutor / 2) ** 2 * k
        return area_mm2 * 1000 / 1_000_000 * self.n_cabos

    # MemoriaEletrodutos!DF  área ocupada [mm²]
    @property
    def area_mm2(self) -> Optional[float]:
        if self.d_externo is None:
            return None
        return PI * (self.d_externo / 2) ** 2 * self.n_cabos


def carga_reserva_cabos(kg_cabos: float, largura_cabos_mm: float, reserva: float, largura: float, camadas: float) -> float:
    """N-1997 9.1.3: peso [kg/m] dos cabos futuros com a seção reserva do projeto (reserva × largura × camadas)
    totalmente preenchida por cabos de mesmo peso por mm de largura que os cabos já previstos no trecho."""
    if not largura_cabos_mm:
        return 0.0
    return kg_cabos / largura_cabos_mm * (reserva or 0) * (largura or 0) * (camadas or 1)


def cabo_passa_no_trecho(nome_trecho: str, rota: str) -> bool:
    """=IF(IFERROR(SEARCH(D$6,$DJ12),),"X","")  -> busca de substring, sem diferenciar maiúsc.
    [OBS-1] substring: 'EA-001' casa com 'EA-0012'. Use rota_tokens() para correspondência exata."""
    if not nome_trecho or not rota:
        return False
    return str(nome_trecho).upper() in str(rota).upper()


def rota_tokens(rota: str) -> list[str]:
    """Correspondência exata (recomendada no app novo): separa por ',' ou ';'."""
    import re
    return [t.strip() for t in re.split(r"[;,]", rota or "") if t.strip()]


# --------------------------------------------------------------------------
# Trecho de leito (MemoriaLeitos colunas D..CV)
# --------------------------------------------------------------------------
@dataclass
class TrechoLeito:
    nome: str                       # linha 6
    aplicacao: str                  # linha 7  (MT soma folga fixa de 40 mm)
    largura: float                  # linha 8  [mm]
    carga_leito: float              # linha 9  [kg/m] peso próprio
    comprimento: float              # linha 10 [m]
    ov_reserva: Optional[float] = None     # linha 329
    ov_camadas: Optional[float] = None     # linha 330
    ov_kg_m_100mm: Optional[float] = None  # linha 344
    ov_vol_comb: Optional[float] = None    # linha 356
    cabos: list[Cabo] = field(default_factory=list)


@dataclass
class ResultadoLeito:
    ocupacao_mm: Optional[float]     # 332
    camadas_necessarias: Optional[int]  # 333
    ocupacao_pct: Optional[float]    # 334
    st_ocupacao: str                 # 335
    reserva_mm: Optional[float]      # 337
    reserva_pct: Optional[float]     # 338
    st_reserva: str                  # 339
    st_geral_ocupacao: str           # 341
    carga_kg_m: Optional[float]      # 346
    carga_pct: Optional[float]       # 347
    st_carga: str                    # 348
    reserva_perm_kg_m: Optional[float]   # 349
    reserva_100_kg_m: Optional[float]    # 350
    reserva_carga_pct: Optional[float]   # 351
    st_reserva_carga: str            # 352
    st_geral_carga: str              # 354
    vol_comb: Optional[float]        # 358
    vol_comb_pct: Optional[float]    # 359
    st_vol_comb: str                 # 360
    st_geral_vol: str                # 362

    @property
    def status_final(self) -> str:
        return "OK" if (self.st_geral_ocupacao, self.st_geral_carga, self.st_geral_vol) == ("OK", "OK", "OK") else "PEND"


def _or(ov, geral):
    return ov if ov not in (None, "") else geral


def calcular_leito(t: TrechoLeito, p: Premissas) -> ResultadoLeito:
    cab = [c for c in t.cabos if c.erro is None]
    # 332  OCUPAÇÃO [mm]
    s = sum(c.largura_mm or 0 for c in cab)
    ocup = s + (40 if str(t.aplicacao)[:2].upper() == "MT" else 0) if s != 0 else None
    # 333  CAMADAS NECESSÁRIAS
    cam_nec = math.ceil(round(ocup / t.largura, 12)) if ocup is not None and t.largura else None
    cam = _or(t.ov_camadas, p.camadas)
    cap_mm = t.largura * cam if t.largura else None
    # 334/335
    ocup_pct = ocup / cap_mm if ocup is not None and cap_mm else None
    st_ocup = "-" if ocup_pct is None else ("OK" if ocup_pct <= 1 else "PEND")
    # 337/338/339
    res_mm = cap_mm - ocup if ocup is not None and cap_mm else None
    res_pct = res_mm / cap_mm if res_mm is not None else None
    st_res = "-" if res_pct is None else ("OK" if res_pct >= _or(t.ov_reserva, p.reserva_leito) else "PEND")
    st1 = "OK" if st_ocup == "OK" and st_res == "OK" else "PEND"

    # 346..354  CARGA
    sk = sum(c.kg_m or 0 for c in cab)
    carga = sk + (t.carga_leito or 0) if sk != 0 else None          # [OBS-2] inclui o peso próprio do leito
    kgadm = _or(t.ov_kg_m_100mm, p.kg_m_100mm)
    cap_kg = kgadm * (t.largura / 100) if t.largura else None
    carga_pct = carga / cap_kg if carga is not None and cap_kg else None
    st_carga = "-" if carga_pct is None else ("OK" if carga_pct <= 1 else "PEND")
    res_perm = cap_kg - carga if carga is not None and cap_kg else None
    kg_res = kgadm if p.modo == "corrigido" else p.kg_m_100mm       # [OBS-3] legado usa H2 geral, ignora override 344
    if p.carga_reserva == "cabos":
        # N-1997 9.1.3: cabos futuros = seção reserva definida no projeto totalmente preenchida por cabos
        res100 = (carga_reserva_cabos(sk, s, _or(t.ov_reserva, p.reserva_leito), t.largura, cam)
                  if res_mm is not None and carga_pct is not None else None)
    else:
        larg_res = res_mm if p.carga_reserva == "livre" or res_mm is None else _or(t.ov_reserva, p.reserva_leito) * t.largura
        res100 = abs(larg_res * kg_res / 100) if res_mm is not None and carga_pct is not None else None
    res_carga_pct = res100 / cap_kg if res100 is not None and cap_kg else None
    st_res_carga = "-" if res_carga_pct is None or carga_pct is None else ("OK" if res_carga_pct + carga_pct <= 1 else "PEND")
    st2 = "OK" if st_carga == "OK" and st_res_carga == "OK" else "PEND"

    # 358..362  VOLUME COMBUSTÍVEL
    sv = sum(c.vol_comb or 0 for c in cab)
    vol = sv if sv != 0 else None
    vol_pct = vol / _or(t.ov_vol_comb, p.vol_comb_max) if vol is not None else None
    if vol_pct is None:
        st_vol = "-"
    else:
        # [OBS-4] limite de volume só é exigido quando há mais de 1 camada
        isento = (p.camadas == 1 and t.ov_camadas in (None, "")) or (p.camadas != 1 and t.ov_camadas == 1)
        st_vol = "OK" if (vol_pct <= 1 or isento) else "PEND"
    st3 = "OK" if st_vol == "OK" else "PEND"

    return ResultadoLeito(ocup, cam_nec, ocup_pct, st_ocup, res_mm, res_pct, st_res, st1,
                          carga, carga_pct, st_carga, res_perm, res100, res_carga_pct, st_res_carga, st2,
                          vol, vol_pct, st_vol, st3)


# --------------------------------------------------------------------------
# Trecho de eletroduto (MemoriaEletrodutos colunas D..CV)
# --------------------------------------------------------------------------
@dataclass
class TrechoEletroduto:
    nome: str                 # linha 6
    aplicacao: str            # linha 7
    diametro_pol: str         # linha 8  ex. 'Ø1.1/2"'
    diametro_mm: float        # linha 9  [OBS-5] usado como diâmetro interno útil
    carga_eletroduto: float   # linha 10
    comprimento: float        # linha 11
    ov_reserva: Optional[float] = None   # linha 330
    cabos: list[Cabo] = field(default_factory=list)


@dataclass
class ResultadoEletroduto:
    ocupacao_mm2: Optional[float]   # 332
    ocupacao_pct: Optional[float]   # 333
    st_ocupacao: str                # 334
    reserva_mm2: Optional[float]    # 336
    reserva_pct: Optional[float]    # 337
    st_reserva: str                 # 338
    status_final: str               # 340
    carga_kg_m: Optional[float]     # 345 (informativo)
    vol_comb: Optional[float]       # 349 (informativo)


def calcular_eletroduto(e: TrechoEletroduto, p: Premissas) -> ResultadoEletroduto:
    cab = [c for c in e.cabos if c.erro is None]
    s = sum(c.area_mm2 or 0 for c in cab)
    ocup = s if s != 0 else None
    area = PI * (e.diametro_mm / 2) ** 2 if e.diametro_mm else None
    pct = ocup / area if ocup is not None and area else None
    res = area - ocup if ocup is not None and area else None
    res_pct = res / area if res is not None else None
    if p.modo == "corrigido":
        # [OBS-5] NBR 5410: 53 % (1 cabo), 31 % (2 cabos), 40 % (3 ou mais)
        limite = limite_nbr5410(sum(c.n_cabos or 0 for c in cab))
        st_o = "-" if pct is None else ("OK" if pct <= limite else "PEND")
        st_r = "-" if res_pct is None else ("OK" if res_pct >= _or(e.ov_reserva, 1 - limite) else "PEND")
    else:
        st_o = "-" if pct is None else ("OK" if pct <= 1 else "PEND")
        st_r = "-" if res_pct is None else ("OK" if res_pct >= _or(e.ov_reserva, p.reserva_eletroduto) else "PEND")
    sk = sum(c.kg_m or 0 for c in cab)
    sv = sum(c.vol_comb or 0 for c in cab)
    return ResultadoEletroduto(ocup, pct, st_o, res, res_pct, st_r,
                               "OK" if st_o == "OK" and st_r == "OK" else "PEND",
                               sk if sk else None, sv if sv else None)


# --------------------------------------------------------------------------
# Comprimentos dos cabos (MemoriaLeitos!B12 / C12)
# --------------------------------------------------------------------------
def comprimento_circuito(cabo: Cabo, trechos: list[TrechoLeito]) -> Optional[float]:
    """B12: soma dos comprimentos dos trechos de LEITO onde o cabo passa ([OBS-6] eletrodutos não entram)."""
    s = sum(t.comprimento or 0 for t in trechos if cabo in t.cabos)
    return s if s else None


def comprimento_cabos(cabo: Cabo, trechos: list[TrechoLeito]) -> Optional[float]:
    """C12 = B12 * nº de cabos do circuito."""
    b = comprimento_circuito(cabo, trechos)
    return b * cabo.n_cabos if b is not None else None
