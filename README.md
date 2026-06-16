# SET50 Social Network Visualization — ข้อมูลจริงจาก SET

โปรเจกต์ Streamlit สำหรับงาน **Create a social network visualization mapping the relationships between listed companies (SET50) and their stakeholders (5) within the Stock Exchange of Thailand (SET)**

## จุดสำคัญของเวอร์ชันนี้

- ใช้รายชื่อบริษัท **SET50 / SET50FF H1 2026** จากเอกสารของตลาดหลักทรัพย์แห่งประเทศไทย (SET)
- ใช้ **ผู้ถือหุ้นใหญ่ 5 อันดับแรกของแต่ละบริษัท** เป็น stakeholder 5 ราย
- ดึงข้อมูลผู้ถือหุ้นจากเว็บไซต์ SET ตอนรันเว็บ ไม่ใช้ข้อมูลที่สร้างขึ้นเอง
- น้ำหนักเส้นในกราฟ = `% การถือหุ้น` จาก SET
- ถ้าดึงข้อมูลจาก SET ไม่สำเร็จ แอปจะไม่สร้างข้อมูลปลอมแทน แต่จะแสดง error

## โครงสร้างไฟล์

```text
set50_streamlit_set_real/
├── app.py
├── requirements.txt
├── README.md
└── data/
    └── set50_constituents_h1_2026.csv
```

## วิธีรันในเครื่อง

```bash
pip install -r requirements.txt
streamlit run app.py
```

## วิธีอัปขึ้น GitHub

1. สร้าง Repository ใหม่บน GitHub เช่น `set50-social-network-set-real`
2. อัปโหลดไฟล์ทั้งหมดในโฟลเดอร์นี้ ไม่ใช่อัปโหลด ZIP อย่างเดียว
3. Commit changes

## วิธี Deploy บน Streamlit Community Cloud

1. เข้า Streamlit Community Cloud
2. กด Create app
3. เลือก GitHub Repository ที่อัปโหลดไว้
4. กรอก Main file path เป็น

```text
app.py
```

5. กด Deploy

## แหล่งข้อมูล

- SET50 / SET100 Index Constituents H1 2026 PDF: https://media.set.or.th/set/Documents/2025/Dec/SET50_100_H1_2026.pdf
- หน้า constituents ของ SET: https://www.set.or.th/th/market/information/securities-list/constituents-list-set50-set100
- หน้า shareholder รายบริษัท เช่น CPALL: https://www.set.or.th/th/market/product/stock/quote/CPALL/major-shareholders

## หมายเหตุเรื่องข้อมูลจริง

ข้อมูลผู้ถือหุ้นบน SET อาจเปลี่ยนตามรอบ book closing / corporate action ของแต่ละบริษัท ดังนั้นผลลัพธ์อาจเปลี่ยนได้เมื่อรันคนละวัน นี่เป็นพฤติกรรมปกติของข้อมูลจริง
