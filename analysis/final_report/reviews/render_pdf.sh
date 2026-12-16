# 重印期末 PDF：Edge headless 先印到 scratchpad，再複製到 analysis/final_report/（與簡報同資料夾）（PDF 若被檢視器開著會被鎖住 → 明確報錯）
S='C:/Users/User/AppData/Local/Temp/claude/s/163230898807/scratchpad'
OUT="c:/Users/User/Documents/Data Mining/esun-agent-etf-final/analysis/final_report/Team07_Final_Report.pdf"
"/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" --headless=new --disable-gpu --no-pdf-header-footer --print-to-pdf="$S/render_tmp.pdf" "file:///C:/Users/User/Documents/Data%20Mining/esun-agent-etf-final/analysis/final_report/paper/Team07_Final_Report.html" >/dev/null 2>&1
cp "$S/render_tmp.pdf" "$OUT" || { echo "PDF 被鎖住（請先關掉 PDF 檢視器）；新版在 $S/render_tmp.pdf"; }
python -c "
import pymupdf as f
from PIL import Image
S='$S/'
d=f.open(S+'render_tmp.pdf');n=d.page_count;print(n)
ims=[]
for i,p in enumerate(d): p.get_pixmap(dpi=70).save(S+f'pg{i+1}.png'); ims.append(Image.open(S+f'pg{i+1}.png'))
w,h=ims[0].size; c=Image.new('RGB',(w*3,h*((n+2)//3)),'white')
for k,im in enumerate(ims): c.paste(im,((k%3)*w,(k//3)*h))
c.save(S+'contact.png')"
