import html, json, pathlib, subprocess, sys
out=pathlib.Path("report")
out.mkdir(exist_ok=True)
lynx=str(pathlib.Path(sys.argv[1]).resolve())
cfg=pathlib.Path(lynx).parent/"lynx.cfg"
if not cfg.is_file(): sys.exit(f"Missing configuration: {cfg}")
cases={"text":("Все авторы","Все авторы"),"link":('<a href="example.html">Все авторы</a>',"Все авторы"),"ascii-select":("<select><option>All authors</option></select>","[All authors]"),"cyrillic-select":("<select><option>Все авторы</option></select>","[Все авторы]"),"topic-select":("<select><option>Все разделы</option></select>","[Все разделы]"),"label-select":('<label>Автор <select><option value="">Все авторы</option></select></label>',"Автор [Все авторы]")}
cases["two-selects"]=(cases["label-select"][0]+' <label>Раздел <select><option value="">Все разделы</option></select></label>',"Автор [Все авторы] Раздел [Все разделы]")
cases["form"]=('<form><label>Поиск <input type="search"></label> '+cases["two-selects"][0]+"</form>",None)
# Additional regression cases: exact output, including surrounding text.
for name, label in {
    "hebrew": "שלום עולם",
    "cjk": "中文選項",
    "four-byte": "A𐐀B",
    "mixed": "AéБ中𐐀Z",
    "accented": "Café",
}.items():
    cases[name] = (f"Before <select><option>{label}</option></select> After", f"Before [{label}] After")
cases["selected-second"] = ("<select><option>ABC</option><option selected>ЖЯ</option></select> END", "[ЖЯ] END")
cases["equal-byte-options"] = ("<select><option>ABCD</option><option selected>ЖЯ</option></select> END", "[ЖЯ] END")
cases["mixed-adjacent"] = ("<select><option>ЖЯ</option></select> <select><option>中文</option></select> END", "[ЖЯ] [中文] END")
cases["wrap-boundary"] = ("0123456789 0123456789 0123456789 <select><option>ЖЯ</option></select> END", "0123456789 0123456789 0123456789 [ЖЯ] END")
cases["ascii-control"] = ('<input size="4" value="ABCD"> END', "ABCD END")
results=[]
for name,(body,expected) in cases.items():
    p=out/(name+".html")
    p.write_text('<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><title>Test</title></head><body>'+body+'</body></html>',encoding="utf-8")
    for width in (40,80,120):
        r=subprocess.run([lynx,f"-cfg={cfg}","-dump","-nolist","-display_charset=UTF-8",f"-width={width}",p.resolve().as_uri()],capture_output=True,timeout=30)
        stem=f"{name}-{width}"
        (out/(stem+".txt")).write_bytes(r.stdout)
        (out/(stem+".stderr")).write_bytes(r.stderr)
        s=r.stdout.decode("utf-8","surrogateescape")
        invalid=[ord(c)-0xdc00 for c in s if 0xdc80<=ord(c)<=0xdcff]
        normalized=" ".join(s.split())
        match=normalized==expected if expected is not None else ("[Все авторы]" in normalized and "[Все разделы]" in normalized)
        results.append(dict(case=name,width=width,exit=r.returncode,invalid=invalid,match=match,output=s,stderr=r.stderr.decode("utf-8","backslashreplace")))
(out/"summary.json").write_text(json.dumps(results,ensure_ascii=True,indent=2),encoding="utf-8")
print(json.dumps(results,ensure_ascii=True,indent=2))
if any(r["exit"] for r in results): sys.exit(2)
print("Mismatches:",sum(not r["match"] or bool(r["invalid"]) for r in results),"of",len(results))
