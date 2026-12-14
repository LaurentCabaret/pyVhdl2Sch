import json


def port(wire):
    """A port: its name, its mode, its type and its constraint as read, and its width as Wire.width gives it."""
    return {
        "name": wire.name,
        "mode": wire.dir,
        "type": wire.type_mark,
        "constraint": None if wire.constraint is None else " ".join(wire.constraint),
        "width": wire.width(),
    }


def write_json(filename, entity):
    """Writes the entity in filename, in JSON: its name and its ports, by mode."""
    ports = entity.inputs + entity.inouts + entity.outputs + entity.linkages
    with open(filename, "w", encoding="utf-8") as file:
        json.dump({"entity": entity.name, "ports": [port(wire) for wire in ports]}, file, indent=2, ensure_ascii=False)
        file.write("\n")
