"""Signal-only ICsprout55 model preparation. Never edit the PDK originals."""
import re

from mpc_macro.svtools import ICS55_STANDARD_LIBRARY as STANDARD_LIBRARY
from mpc_macro.svtools import declarations, library_texts, parse_text

STANDARD_MODELS = tuple(f'models/ICsprout55_9T{vt}VT_basic.v' for vt in 'HLS')
IO_MODEL = 'models/IC055L_GPIO3P3V_CDG.v'


def model_text(root, group):
    return library_texts(root, [group])[0][1]


def io_definitions(data):
    # These legacy fault-simulator directives have no bearing on naming.
    text = re.sub(r'(?m)^[ \t]*`(?:(?:no)?suppress_faults|(?:en|dis)able_portfaults)\b.*$', '', data.decode())
    return set(declarations(parse_text(text), allow_udp=True))
