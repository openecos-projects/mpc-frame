"""Signal-only ICsprout55 model preparation. Never edit the PDK originals."""
import re

from mpc_macro.macro_contract import MacroError
from mpc_macro.svtools import declarations, library_texts, parse_text, syntax

STANDARD_LIBRARY = 'ics55-9t-basic'
STANDARD_MODELS = tuple(f'models/ICsprout55_9T{vt}VT_basic.v' for vt in 'HLS')
IO_MODEL = 'models/IC055L_GPIO3P3V_CDG.v'


def model_text(root, group):
    text = library_texts(root, [group])[0][1]
    if group['name'] != STANDARD_LIBRARY:
        return text
    if group.get('functional') is not True:
        raise MacroError('ICsprout55 9T simulation requires functional=true')

    # $setuphold and $recrem normally drive delayed_* nets. After removing
    # specify blocks, forward the real pins at zero delay. Select only nets
    # whose suffix names an input of this cell (never derived __bar nets).
    tree = parse_text(text)
    edits = []
    members = tree.root.members if tree.root.kind == syntax.SyntaxKind.CompilationUnit else [tree.root]
    for cell in members:
        if cell.kind != syntax.SyntaxKind.ModuleDeclaration:
            continue
        inputs = {d.name.valueText for port in cell.members
                  if port.kind == syntax.SyntaxKind.PortDeclaration and str(port.header).strip() == 'input'
                  for d in port.declarators if hasattr(d, 'name')}
        for net in cell.members:
            if net.kind != syntax.SyntaxKind.NetDeclaration:
                continue
            links = []
            for decl in net.declarators:
                if not hasattr(decl, 'name'):
                    continue
                name = decl.name.valueText
                if name.startswith('delayed_') and not name.endswith('__bar'):
                    pin = name.removeprefix('delayed_')
                    if pin not in inputs:
                        raise MacroError(f'unknown timing input {cell.header.name.valueText}.{pin}')
                    links.append(f'\n\tassign {name} = {pin};')
            if links:
                token = net.getLastToken()
                edits.append((token.location.offset + len(token.rawText.encode()), ''.join(links)))
    source = text.encode()
    parts = []
    start = 0
    for offset, links in edits:
        parts.extend((source[start:offset], links.encode()))
        start = offset
    return (b''.join(parts) + source[start:]).decode()


def io_definitions(data):
    # These legacy fault-simulator directives have no bearing on naming.
    text = re.sub(r'(?m)^[ \t]*`(?:(?:no)?suppress_faults|(?:en|dis)able_portfaults)\b.*$', '', data.decode())
    return set(declarations(parse_text(text), allow_udp=True))
