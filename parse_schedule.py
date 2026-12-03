def parse_schedule(lines):
    # 1. Найти заголовок 11-11
    group_x = None
    group_y = None
    for line in lines:
        m = re.search(r"[ГТ]р\.\s*(\d+\s*-\s*\d+)", line["text"])
        if m:
            name = m.group(1).replace(" ", "")
            if name == MY_GROUP:
                group_x = line["x0"]
                group_y = line["y0"]
                print("Found " + MY_GROUP + " at X=" + str(group_x) + " Y=" + str(group_y))
                break
    
    if group_x is None:
        print("Group not found!")
        return []
    
    # 2. Найти следующий заголовок в той же колонке (X ± 30)
    next_group_y = None
    for line in lines:
        if line["y0"] <= group_y:
            continue
        if abs(line["x0"] - group_x) > 30:
            continue
        m = re.search(r"[ГТ]р\.\s*(\d+\s*-\s*\d+)", line["text"])
        if m:
            next_group_y = line["y0"]
            print("Next group in same column at Y=" + str(next_group_y))
            break
    
    if next_group_y is None:
        print("No next group found, using Y+500 as limit")
        next_group_y = group_y + 500
    
    # 3. Брать строки с X в узком диапазоне и Y между заголовками
    x_min = group_x - 50
    x_max = group_x + 50
    
    print("Filtering: X in [" + str(x_min) + ".." + str(x_max) + "], Y in [" + str(group_y) + ".." + str(next_group_y) + "]")
    
    pairs = []
    print("\n=== LINES ===")
    for line in lines:
        x0 = line["x0"]
        y0 = line["y0"]
        text = line["text"]
        
        if x0 < x_min or x0 > x_max:
            continue
        if y0 <= group_y or y0 >= next_group_y:
            continue
        
        # ИЗМЕНЕНО: захватываем и прочерки "1.-"
        m = re.match(r"^([1-6])[\.\s]*(.*)", text)
        if not m:
            continue
        
        num = int(m.group(1))
        subj_raw = m.group(2).strip()
        
        # Режем склейку колонок
        subj_raw = re.split(r"\s+[1-6]\s*[.\-]", subj_raw)[0].strip()
        
        print("  num=" + str(num) + " raw=[" + subj_raw + "]")
        
        base, room = extract_room_and_base(subj_raw)
        subj, room, to = apply_rules(base, room)
        start, end = to if to else BELLS.get(str(num), ("--:--", "--:--"))
        
        display = subj
        if room and room not in subj:
            display = subj + " (" + room + ")"
        
        pairs.append({"num": num, "start": start, "end": end, "subject": display, "room": room})
    
    print("\n=== FINAL ===")
    for p in pairs:
        print("  " + str(p["num"]) + ". " + p["start"] + "-" + p["end"] + " " + p["subject"])
    return pairs
