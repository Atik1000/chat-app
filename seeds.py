from rooms import DawaRooms

rooms = [
    {"room_name": "Aloe", "floor": "ground_floor"},
    {"room_name": "Ginger", "floor": "ground_floor"},
    {"room_name": "Lemongrass", "floor": "ground_floor"},
    {"room_name": "Lavender", "floor": "first_floor"},
    {"room_name": "Mint", "floor": "first_floor"},
    {"room_name": "Rosemary", "floor": "first_floor"},
]

for room in rooms:
    if not DawaRooms.objects(room_name=room["room_name"]).first():
        DawaRooms(**room).save()
        print(f"Created: {room['room_name']}")
    else:
        print(f"Already exists: {room['room_name']}")