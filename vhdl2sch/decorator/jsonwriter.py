import json


def constraint(wire):
    """The constraint as read: the words between the first parentheses after the type, as "7 downto 0", or for an
    integer, "range" and the words of its range, as "range 0 to 7"; None without one."""
    if wire.integer_range is not None:
        return " ".join(["range"] + wire.integer_range)
    return None if wire.constraint is None else " ".join(wire.constraint)


def port(wire):
    """A port: its name, its mode, its type, its constraint as read, the constraints of its elements, one per level,
    as ["7 downto 0"] for t_arr(0 to 3)(7 downto 0), and its width as Wire.width gives it."""
    return {
        "name": wire.name,
        "mode": wire.dir,
        "type": wire.type_mark,
        "constraint": constraint(wire),
        "element_constraints": [" ".join(level) for level in wire.element_constraints],
        "width": wire.width(),
    }


def document(entity):
    """The entity as its JSON file gives it: the name and the version of the format, then the name of the entity and
    its ports, in the order of the file."""
    return {"format": "vhdl2sch-entity", "version": "0.0", "entity": entity.name,
            "ports": [port(wire) for wire in entity.ports]}


def write_json(filename, data):
    """Writes a document in filename, in JSON."""
    with open(filename, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)
        file.write("\n")
