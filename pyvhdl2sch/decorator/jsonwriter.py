import json


def constraint(wire):
    """The constraint as read: the words between the parentheses after the type, as "7 downto 0", or for an integer,
    "range" and the words of its range, as "range 0 to 7"; None without one."""
    if wire.integer_range is not None:
        return " ".join(["range"] + wire.integer_range)
    return None if wire.constraint is None else " ".join(wire.constraint)


def port(wire):
    """A port: its name, its mode, its type and its constraint as read, and its width as Wire.width gives it."""
    return {
        "name": wire.name,
        "mode": wire.dir,
        "type": wire.type_mark,
        "constraint": constraint(wire),
        "width": wire.width(),
    }


def write_json(filename, entity):
    """Writes the entity in filename, in JSON: the name and the version of the format, then the name of the entity
    and its ports, by mode."""
    ports = entity.inputs + entity.inouts + entity.outputs + entity.linkages
    with open(filename, "w", encoding="utf-8") as file:
        document = {"format": "pyvhdl2sch-entity", "version": "0.0", "entity": entity.name,
                    "ports": [port(wire) for wire in ports]}
        json.dump(document, file, indent=2, ensure_ascii=False)
        file.write("\n")
