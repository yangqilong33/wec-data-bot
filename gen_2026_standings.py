# 生成 2026 赛季积分榜插入 payload（数据来源 fiawec.com/en/season/2026，2026-12-03 抓取）
import json, uuid

SITE_ID = "01a234e2-e7f7-7129-b257-893e4eab6d3c"

def cell(col, val, typ="text"):
    if val is None:
        return {"type": "null", "column": col}
    return {"type": typ, "column": col, "value": str(val)}

def row(category, pos, entity, points, car=None, man=None, team=None, drivers=None):
    return {"cells": [
        cell("id", str(uuid.uuid4())),
        cell("season", 2026, "integer"),
        cell("category", category),
        cell("pos", pos, "integer"),
        cell("entity", entity),
        cell("car_number", car),
        cell("manufacturer", man),
        cell("team", team),
        cell("drivers", json.dumps(drivers, ensure_ascii=False) if drivers else None, "json"),
        cell("points", points, "integer"),
    ]}

manufacturers = [
    ("Toyota", 215), ("BMW", 172), ("Ferrari", 150), ("Cadillac", 143),
    ("Alpine", 122), ("Aston Martin", 58), ("Peugeot", 42), ("Genesis", 14),
]

# (car, manufacturer, [drivers], points)
hypercar_drivers = [
    ("8", "Toyota", ["Brendon Hartley", "Ryō Hirakawa", "Sébastien Buemi"], 115),
    ("7", "Toyota", ["Kamui Kobayashi", "Mike Conway", "Nyck de Vries"], 97),
    ("15", "BMW", ["Kevin Magnussen", "Raffaele Marciello"], 85),
    ("38", "Cadillac", ["Earl Bamber", "Sébastien Bourdais"], 81),
    ("20", "BMW", ["René Rast", "Robin Frijns"], 81),
    ("15", "BMW", ["Dries Vanthoor"], 79),
    ("38", "Cadillac", ["Jack Aitken"], 77),
    ("51", "Ferrari", ["Alessandro Pier Guidi", "Antonio Giovinazzi", "James Calado"], 74),
    ("50", "Ferrari", ["Antonio Fuoco", "Miguel Molina", "Nicklas Nielsen"], 72),
    ("20", "BMW", ["Sheldon van der Linde"], 71),
    ("12", "Cadillac", ["Norman Nato", "Will Stevens"], 58),
    ("35", "Alpine", ["Charles Milesi", "Ferdinand Habsburg"], 57),
    ("36", "Alpine", ["Jules Gounon", "Victor Martins"], 54),
    ("83", "Ferrari", ["Philip Hanson", "Robert Kubica", "Yifei Ye"], 49),
    ("35", "Alpine", ["António Félix da Costa"], 44),
    ("007", "Aston Martin", ["Harry Tincknell", "Tom Gamble"], 42),
    ("12", "Cadillac", ["Louis Delétraz"], 26),
    ("94", "Peugeot", ["Loïc Duval", "Malthe Jakobsen", "Théo Pourchaire"], 24),
    ("36", "Alpine", ["Frédéric Makowiecki"], 14),
    ("17", "Genesis", ["André Lotterer", "Luis Felipe Derani", "Mathys Jaubert"], 11),
    ("93", "Peugeot", ["Nick Cassidy", "Paul di Resta"], 10),
    ("12", "Cadillac", ["Alex Lynn"], 8),
    ("007", "Aston Martin", ["Ross Gunn"], 8),
    ("93", "Peugeot", ["Stoffel Vandoorne"], 6),
    ("009", "Aston Martin", ["Alex Riberas", "Marco Sørensen"], 6),
    ("93", "Peugeot", ["Alex Quinn"], 4),
    ("12", "Cadillac", ["Ricky Taylor"], 2),
    ("19", "Genesis", ["Daniel Juncadella", "Mathieu Jaminet", "Paul-Loup Chatin"], 0),
    ("009", "Aston Martin", ["Roman de Angelis"], 0),
]

# (car, manufacturer, team, points)
lmgt3_teams = [
    ("33", "Corvette", "TF Sport", 107),
    ("92", "Porsche", "The Bend Manthey", 99),
    ("69", "BMW", "Team WRT", 78),
    ("34", "Corvette", "Racing Team Turkey by TF", 70),
    ("23", "Aston Martin", "Heart of Racing Team", 69),
    ("21", "Ferrari", "Vista AF Corse", 68),
    ("27", "Aston Martin", "Heart of Racing Team", 64),
    ("91", "Porsche", "Manthey DK Engineering", 64),
    ("10", "McLaren", "Garage 59", 57),
    ("32", "BMW", "Team WRT", 48),
    ("78", "Lexus", "Akkodis ASP Team", 41),
    ("87", "Lexus", "Akkodis ASP Team", 38),
    ("61", "Mercedes", "Iron Lynx", 31),
    ("58", "McLaren", "Garage 59", 22),
    ("79", "Mercedes", "Iron Lynx", 18),
    ("88", "Ford", "Proton Competition", 16),
    ("54", "Ferrari", "Vista AF Corse", 13),
    ("77", "Ford", "Proton Competition", 13),
]

lmgt3_drivers = [
    ("33", "Corvette", ["Jonny Edgar"], 107),
    ("33", "Corvette", ["Nicky Catsburg"], 103),
    ("92", "Porsche", ["Riccardo Pera", "Richard Lietz", "Yasser Shahin"], 99),
    ("33", "Corvette", ["Ben Keating"], 85),
    ("69", "BMW", ["Anthony McIntosh", "Daniel Harper", "Parker Thompson"], 78),
    ("34", "Corvette", ["Charlie Eastwood", "Peter Dempsey", "Salih Yoluç"], 70),
    ("23", "Aston Martin", ["Gray Newell", "Jonny Adam"], 69),
    ("21", "Ferrari", ["Alessio Rovera", "François Hériau", "Simon Mann"], 68),
    ("23", "Aston Martin", ["Eduardo Barrichello"], 66),
    ("27", "Aston Martin", ["Ian James", "Mattia Drudi", "Zacharie Robichon"], 64),
    ("91", "Porsche", ["Ayhancan Güven", "James Cottingham", "Timur Boguslavskiy"], 64),
    ("10", "McLaren", ["Antares Au", "Marvin Kirchhöfer", "Thomas Fleming"], 57),
    ("32", "BMW", ["Augusto Farfus", "Darren Leung", "Sean Gelael"], 48),
    ("78", "Lexus", ["Hadrien David", "Tom Van Rompuy"], 41),
    ("87", "Lexus", ["Clemens Schmid", "José María López", "Petru Umbrărescu"], 38),
    ("78", "Lexus", ["Jack Hawksworth"], 36),
    ("61", "Mercedes", ["Maxime Martin", "Rui Andrade"], 31),
    ("33", "Corvette", ["Blake McDonald"], 22),
    ("58", "McLaren", ["Alexander West", "Benjamin Goethe", "Finn Gehrsitz"], 22),
    ("79", "Mercedes", ["Johannes Zelger", "Lin Hodenius", "Matteo Cressoni"], 18),
    ("88", "Ford", ["Giammarco Levorato", "Logan Sargeant", "Stefano Gattuso"], 16),
    ("54", "Ferrari", ["Davide Rigon", "Francesco Castellacci", "Thomas Flohr"], 13),
    ("77", "Ford", ["Ben Tuck", "Eric Powell", "Sebastian Priaulx"], 13),
    ("78", "Lexus", ["Esteban Masson"], 5),
    ("33", "Corvette", ["Nicolás Varrone"], 4),
    ("23", "Aston Martin", ["Kobe Pauwels"], 3),
]

batches = {
    "hypercar_manufacturers": [
        row("hypercar_manufacturers", i + 1, name, pts, man=name)
        for i, (name, pts) in enumerate(manufacturers)
    ],
    "hypercar_drivers": [
        row("hypercar_drivers", i + 1, " / ".join(ds), pts, car=car, man=man, drivers=ds)
        for i, (car, man, ds, pts) in enumerate(hypercar_drivers)
    ],
    "lmgt3_teams": [
        row("lmgt3_teams", i + 1, team, pts, car=car, man=man, team=team)
        for i, (car, man, team, pts) in enumerate(lmgt3_teams)
    ],
    "lmgt3_drivers": [
        row("lmgt3_drivers", i + 1, " / ".join(ds), pts, car=car, man=man, drivers=ds)
        for i, (car, man, ds, pts) in enumerate(lmgt3_drivers)
    ],
}

for cat, rows in batches.items():
    payload = {"siteId": SITE_ID, "tableName": "wec_standings",
               "requestId": str(uuid.uuid4()), "rows": rows}
    path = f"insert_2026_{cat}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    print(cat, len(rows), "rows ->", path)