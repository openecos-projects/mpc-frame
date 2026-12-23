"""Build simulation views for the ICS55 v2 models without editing the originals."""
from pathlib import Path

from mpc_macro.svtools import declarations, library_texts, parse_text, syntax


STANDARD_LIBRARY = 'ics55-9t'


def library_text(root: Path, group: dict) -> str:
    name, text = library_texts(root, [group])[0]
    if name != STANDARD_LIBRARY or not group.get('functional'):
        return text

    # The 9T $setuphold/$recrem checks drive delayed_<pin>. Removing specify
    # leaves those wires floating. Reconnect only wires matching input pins,
    # never logic such as delayed_SE__bar which is driven by an inverter.
    source = text.encode()
    parts = [b'// ICS55 v2 functional view: timing-check inputs connected at zero delay.\n']
    start = 0
    tree = parse_text(text)
    for module in tree.root.members:
        if module.kind != syntax.SyntaxKind.ModuleDeclaration:
            continue
        inputs, wires = [], set()
        for member in module.members:
            if (member.kind == syntax.SyntaxKind.PortDeclaration
                    and member.header.direction.valueText == 'input'):
                inputs.extend(item.name.valueText for item in member.declarators[::2])
            elif member.kind == syntax.SyntaxKind.NetDeclaration:
                wires.update(item.name.valueText for item in member.declarators[::2])
        assignments = ''.join(f'  assign delayed_{pin} = {pin};\n'
                              for pin in inputs if f'delayed_{pin}' in wires)
        if assignments:
            end = module.endmodule.location.offset
            parts.extend((source[start:end], assignments.encode()))
            start = end
    parts.append(source[start:])
    return b''.join(parts).decode()


def io_declarations(original: bytes) -> set[str]:
    # Slang does not recognize these simulator fault-injection directives.
    # Omit them for the name collision check only. Ship the original IO model.
    directives = {'`suppress_faults', '`nosuppress_faults',
                  '`enable_portfaults', '`disable_portfaults'}
    text = '\n'.join(line for line in original.decode().splitlines() if line.strip() not in directives)
    return set(declarations(parse_text(text), allow_udp=True))
