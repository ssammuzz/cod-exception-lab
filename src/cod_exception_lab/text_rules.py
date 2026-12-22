"""Rules for the details and the messages of an order. They do not use any model.

They are word lists and regular expressions for Spanish, written with the development set and
nothing else. docs/review-policy.md says what each reason means.
"""

import re
import unicodedata
from collections.abc import Iterator, Sequence
from enum import StrEnum

from cod_exception_lab.events import OrderStatus
from cod_exception_lab.orders import Author, Message, OrderDetails, OrderSnapshot


class TextReason(StrEnum):
    CUSTOMER_CANCELS = "customer_cancels"
    PRODUCT_CHANGE = "product_change"
    QUANTITY_CHANGE = "quantity_change"
    ADDRESS_CHANGE = "address_change"
    DATE_CHANGE = "date_change"
    PRICE_DISPUTE = "price_dispute"
    SUPPLY_PROBLEM = "supply_problem"
    UNCLEAR = "unclear"


def _phrases(lines: str) -> re.Pattern[str]:
    """Each line is a way to say something. Groups and ``|`` work as in a regular expression."""
    ways = [line.strip().replace("(", "(?:") for line in lines.strip().splitlines()]
    return re.compile(rf"\b(?:{'|'.join(ways)})\b")


SHORT_FORMS = dict(
    pair.replace("&", " ").split("=")
    for pair in """
        q=que k=que xq=porque pq=porque x=por d=de pa=para tmb=tambien tb=tambien tbn=tambien
        xfa=por&favor porfa=por&favor porfavor=por&favor xfavor=por&favor pls=por&favor
        kiero=quiero qiero=quiero stoy=estoy toy=estoy
        cra=carrera kra=carrera cr=carrera cl=calle av=avenida jr=jiron col=colonia
    """.split()
)
NUMBERS = {
    word: number
    for number, words in enumerate(
        ["un uno una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez"],
        1,
    )
    for word in words.split()
}
WEEKDAYS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
COLORS = set(
    "negro blanco rojo azul verde gris beige rosado rosa morado lila amarillo naranja cafe marron "
    "dorado plateado plata celeste vino crema turquesa fucsia nude".split()
)

# What the customer says.
CANCELS = _phrases("""
    no (me )?(lo |la |los |las )?(voy a |vamos a |pienso )?(quiero|quieren|queremos|deseo|querer)
    no (me )?(lo |la |los |las )?(voy a |vamos a |pienso )?(necesito|recibir|recibirlo|recibo)
    no (me )?(lo |la |los |las )?(mande|envie|despache|traiga)[ns]?
    cancel(a|e|en|ar|o|es|elo|ela|enlo|enla|alo|ala|arlo|arla|amos)
    anul(a|e|en|ar|elo|ela|enlo|alo|arlo)
    desisto|me arrepenti|me desanime|dejelo asi|dejemoslo asi
    ya (lo |la |me )?(compre|consegui|conseguimos|compramos)
""")
NOT_A_CANCELLATION = _phrases("""
    no (me )?(lo |la |los |las )?(vayan? a |quiero |quisiera )?(cancel|anul)[a-z]*
    no es que no|sin cancelar
    otros? pedidos?|otra compra|(el|la) anterior
    la (vez|otra) pasada|(mes|ano|semana) pasad[oa]
""")
WANTS_IT = _phrases("""
    confirm(o|ado|ada|amos)
    si (lo|la|los|las) (quiero|recibo|deseo)
    (mande|manden|envie|envien)(lo|la|los|las|me|melo|mela)?
    si (por favor|claro|senor|senora)|dale|de una|va pues|procedan
""")
UNDECIDED = _phrases("""
    (lo|la) voy a pensar|pensar(lo|la)|lo pienso
    consult(ar|o|arlo)|preguntarle a
    (y |yo )(le|les) aviso
    (le|les|te) (aviso|digo|confirmo) (luego|despues|manana|mas tarde|en un rato)
    (manana|luego|despues) (le|les|te) (aviso|digo|confirmo)
    (todavia |aun )?no (se|decido|estoy segur[oa])
    quien (habla|es|escribe)|numero equivocado|se equivoco de numero
    (yo )?no (pedi|he pedido|hice|ordene|solicite)
""")
ADDS_SOMETHING = _phrases("""
    (agreg|anad|sum)(a|ue|ueme|uenme|ame|eme|enme|enle|ele|ale|ar|arle)
    incluya(n|me)?
    (tambien|ademas|aparte) (quiero|quisiera|mande|mandeme|envie|envieme|me manda)
    (tambien|ademas|aparte) (un|una|unos|unas|el|la)
""")
SWAPS = _phrases("""
    en (vez|lugar) de
    cambi(ar|e|en|o|arlo|arla|elo|eme|enme) (me )?(de|el|la|por|a|al)
    otr[oa] (color|talla|modelo|referencia)
""")
AFTER_RECEIVING = _phrases("""
    si (me|no me|le|les) (queda|gusta|sirve)[a-z]*
    devolucion|garantia|cambios
""")
CONDITION = _phrases("""
    (solo|unicamente|solamente|siempre y) (si|cuando|que sea)
    con tal (de )?que
""")
ANOTHER_PLACE = _phrases("""
    (otra|nueva|cambi[a-z]+ (de |la )?|corregir (la )?) ?direccion
    me mude|nos mudamos|es donde (trabajo|vivo|estoy)
    (mand|envi|entreg|llev|dej)[a-z]* (a|en|al) (la )?(casa|oficina|local|tienda) de mi
    (mand|envi|entreg|llev|dej)[a-z]* (a|en|al) (la |el |mi )?(oficina|trabajo|local)
""")
COLOR_OF_THE_HOUSE = _phrases("""
    (casa|porton|puerta|reja|rejas|edificio|fachada|pared) (de color |color )?[a-z]+
""")
STREET = _phrases("""
    calle|carrera|avenida|jiron|pasaje|diagonal|transversal|manzana|mz|lote|colonia
""")
ANOTHER_WEEK = _phrases("""
    (otra|proxima|siguiente) semana|semana (que viene|entrante)|(otro|proximo) mes
    fin de mes|quincena|reprogram[a-z]+|aplaz[a-z]+
    no (voy a )?est(oy|ar|are|amos) (en|esta|esos|ese)
""")
FROM_A_DAY = re.compile(
    r"\b(?:a partir del?|desde el|recien el|para el|despues del?|hasta el) (?:dia )?(\d{1,2})\b"
)
AFTER_A_DAY = re.compile(r"\b(?:despues del?|hasta el|pasado el) (?:dia )?(\d{1,2})\b")
MOVE_TO_WEEKDAY = re.compile(
    r"\b(?:mejor|puede ser|podria ser|pasen|traigan\w*|entreguen\w*|que sea|recien)"
    rf" (?:el |para el )?({'|'.join(WEEKDAYS)})\b"
)
MONEY = re.compile(
    r"(?:(?P<sign>\$|s/\.?)\s*)?(?P<number>\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d{1,2})?)"
    r"\s*(?P<unit>(?:mil|lucas|lukas|soles|pesos)\b)?"
)

# What the store and the supplier say.
STORE_IS_WAITING = _phrases("""
    no (entregar|despachar|enviar|mandar) hasta
    (pendiente|falta) (de )?(confirm|respuesta)[a-z]*
    esperando (respuesta|confirmacion|que)|en espera de|no (responde|contesta)
""")
RAN_OUT = _phrases("""
    agotad[oa]s?|agoto|descontinuad[oa]|en cero
    (sin|fuera de) (stock|existencias?)
    (ya )?no (nos )?(hay|tenemos|queda|quedan|tengo|contamos|viene|manejamos)
    se (termino|terminaron|acabo|acabaron)
""")
SUPPLIER_IS_LATE = _phrases("""
    (nos )?vuelven? a llegar|llegan? (hasta|recien)
    demora[a-z]*|retras[a-z]+|se atraso|hasta la (otra|proxima) semana
""")
OTHER_MODEL = _phrases("""
    no (es|son) (la|el|los|las)|es (la|el) (version|modelo)
    ese codigo es|otra referencia
""")
AVAILABLE = _phrases("""
    ya (entro|llego|entraron|llegaron)|disponibles?|listo para
    si (hay|tenemos|queda|quedan)|hay stock|stock confirmado
""")

# If the customer and the supplier only use these words, there is nothing to interpret.
PLAIN = set(
    "si ok okay ya listo dale va claro perfecto genial bueno bien muy todo esta gracias muchas mil "
    "confirmo confirmado confirmada confirmamos entonces buenas buenos buen dia dias tardes noches "
    "hola senor senora senorita vecino vecina amigo amiga por favor espero lo la los las el mi "
    "pedido quedo pendiente de entrega ahi aqui recibido correcto una acuerdo con gusto excelente "
    "quiero mandelo mandela mande envielo envien stock hoy sale salio manana en tarde".split()
)


def normalize(text: str) -> str:
    """Lower case, without accents, with common abbreviations written in full."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"([a-z])\1{2,}", r"\1", text)
    return re.sub(r"[a-z]+", lambda word: SHORT_FORMS.get(word[0], word[0]), text)


def text_reviews(order: OrderSnapshot) -> set[TextReason]:
    """Why the details or the messages need a person. Nothing if the order is closed."""
    current = order.current
    if order.closing:
        return set()
    reasons = set()
    details = order.details
    if details and current.status == OrderStatus.CONFIRMED and 0 < current.stock < details.quantity:
        reasons.add(TextReason.SUPPLY_PROBLEM)
    for number, message in enumerate(order.messages):
        text = normalize(message.text)
        answered = _answered_yes(order.messages[number + 1 :])
        if message.author == Author.SUPPLIER:
            reasons |= _supplier(text, details)
            continue
        if _wrong_price(text, order):
            reasons.add(TextReason.PRICE_DISPUTE)
        if message.author == Author.STORE:
            if STORE_IS_WAITING.search(text):
                reasons.add(TextReason.UNCLEAR)
            continue
        cancels = bool(CANCELS.search(text)) and not NOT_A_CANCELLATION.search(text)
        undecided = bool(UNDECIDED.search(text))
        if WANTS_IT.search(text) and not cancels and not undecided:
            reasons -= {TextReason.CUSTOMER_CANCELS, TextReason.UNCLEAR}
        if cancels:
            reasons.add(TextReason.CUSTOMER_CANCELS)
        if undecided:
            reasons.add(TextReason.UNCLEAR)
        if details:
            reasons.update(_changes(text, details, answered))
    return reasons


def is_plain(order: OrderSnapshot) -> bool:
    """Whether the customer and the supplier only used words of a simple confirmation.

    There is nothing to interpret, so asking a model would be a waste.
    """
    return all(
        set(re.findall(r"[a-z]+|\d+", normalize(message.text))) <= PLAIN
        for message in order.messages
        if message.author != Author.STORE
    )


def _changes(text: str, details: OrderDetails, answered_yes: bool) -> Iterator[TextReason]:
    variant = normalize(f"{details.product} {details.variant}")
    later = AFTER_RECEIVING.search(text)
    wanted = _other_variants(text, variant)
    if not later and (
        ADDS_SOMETHING.search(text)
        or (wanted and not answered_yes)
        or (SWAPS.search(text) and not answered_yes)
    ):
        yield TextReason.PRODUCT_CHANGE
    elif CONDITION.search(text) and not answered_yes and not _mentions(text, variant):
        yield TextReason.UNCLEAR
    if any(quantity != details.quantity for quantity in _quantities(text)):
        yield TextReason.QUANTITY_CHANGE

    if ANOTHER_PLACE.search(text) or _other_street(text, normalize(details.address)):
        yield TextReason.ADDRESS_CHANGE

    day = details.delivery_date.day
    moved = MOVE_TO_WEEKDAY.search(text)
    if (
        ANOTHER_WEEK.search(text)
        or any(int(found) > day for found in FROM_A_DAY.findall(text))
        or any(int(found) == day for found in AFTER_A_DAY.findall(text))
        or (moved and moved[1] != WEEKDAYS[details.delivery_date.weekday()])
    ):
        yield TextReason.DATE_CHANGE


def _supplier(text: str, details: OrderDetails | None) -> set[TextReason]:
    variant = normalize(f"{details.product} {details.variant}") if details else ""
    clauses = re.split(r"[.,;:]\s|\bpero\b|\baunque\b", text)
    problem = False
    for clause in clauses:
        about_another = _other_variants(clause, variant) and not _mentions(clause, variant)
        if about_another:
            continue
        if RAN_OUT.search(clause) or SUPPLIER_IS_LATE.search(clause) or OTHER_MODEL.search(clause):
            problem = True
        elif AVAILABLE.search(clause):
            problem = False
    return {TextReason.SUPPLY_PROBLEM} if problem else set()


def _answered_yes(later: Sequence[Message]) -> bool:
    """Whether the store said yes and the customer did not ask for anything else."""
    return (
        bool(later)
        and later[0].author == Author.STORE
        and bool(re.match(r"(?:si|claro|asi es|correcto|listo)\b", normalize(later[0].text)))
    )


def _singular(word: str) -> str:
    word = re.sub(r"(?:es|s)$", "", word) if len(word) > 4 else word
    return word[:-1] + "o" if word.endswith("a") and word[:-1] + "o" in COLORS else word


def _traits(text: str) -> set[str]:
    text = COLOR_OF_THE_HOUSE.sub("", text)
    colors = {_singular(word) for word in re.findall(r"[a-z]+", text)} & COLORS
    sizes = re.findall(r"\b(?:tallas?|numero|la|una) (xs|s|m|l|xl|xxl|\d{1,2})\b", text)
    return colors | {f"talla {size}" for size in sizes}


def _mentions(text: str, variant: str) -> bool:
    return bool(_traits(text) & _traits(variant))


def _other_variants(text: str, variant: str) -> set[str]:
    """Colors and sizes in the text that are not the ordered ones."""
    ordered = _traits(variant)
    kinds = {trait.startswith("talla") for trait in ordered}
    return {trait for trait in _traits(text) - ordered if trait.startswith("talla") in kinds}


def _quantities(text: str) -> Iterator[int]:
    """Numbers of units, such as "que sean 3" or "mándeme dos"."""
    number = rf"(\d{{1,2}}|{'|'.join(NUMBERS)})"
    not_units = (
        r"(?!\s*(?:soles|pesos|mil|lucas|dias?|horas?|semanas?|meses|am|pm|de la|de \w+bre|kg|cm"
        r"|litros|[:/.,#-]\s*\d|\d))"
    )
    asks = (
        r"(?:que sean?|mejor|mandeme|envieme|manden(?:me)?|quiero|quisiera|necesito|deme|serian?"
        r"|dejeme|confirmo (?:los|las)|si (?:los|las)|son|me llevo|solo|solamente)"
    )
    for found in re.finditer(rf"\b{asks} (?:solo |los |las )?{number}\b{not_units}", text):
        value = found[1]
        yield int(value) if value.isdigit() else NUMBERS[value]
    if re.search(rf"\b(?:otr[oa]|{number}) mas\b", text) or re.search(r"\bel doble\b", text):
        yield 0  # More than what is registered.


def _other_street(text: str, address: str) -> bool:
    """Whether the text has a street with numbers that are not in the registered address."""
    if not STREET.search(text):
        return False
    numbers = set(re.findall(r"\d+", text)) - set(re.findall(r"\d+", address))
    return bool(numbers)


def _wrong_price(text: str, order: OrderSnapshot) -> bool:
    current = order.current
    agreed = current.agreed_amount
    # Colombian pesos do not use cents. The others are saved in cents.
    decimals = 0 if current.agreed_currency == "COP" else 2
    quantity = order.details.quantity if order.details else 1
    right = {agreed, agreed / quantity}
    for found in MONEY.finditer(text):
        if not (found["sign"] or found["unit"]):
            continue
        number = found["number"]
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", number):
            value = float(re.sub(r"[.,]", "", number))
        else:
            value = float(number.replace(",", "."))
        if found["unit"] in ("mil", "lucas", "lukas"):
            value *= 1000 if value < 1000 else 1
        if round(value * 10**decimals) not in {round(price) for price in right}:
            return True
    return False
