@echo off
chcp 65001 >nul
echo ===================================================
echo  Web Scraper Studio - Windows .exe Olusturucu
echo ===================================================

if not exist venv_build (
    echo [1/4] Sanal Python ortami olusturuluyor...
    python -m venv venv_build
)

call venv_build\Scripts\activate.bat

echo [2/4] Gerekli kutuphaneler kuruluyor...
pip install --upgrade pip
pip install -r requirements.txt

echo [3/4] PyInstaller ile .exe derleniyor (3-5 dk surebilir)...
pyinstaller --noconfirm --clean --onedir ^
    --name "WebScraperStudio" ^
    --collect-all gradio ^
    --collect-all gradio_client ^
    --collect-all safehttpx ^
    --collect-all groovy ^
    --collect-all scrapy ^
    --collect-all playwright ^
    --hidden-import pymysql ^
    --hidden-import openpyxl ^
    --hidden-import lxml.etree ^
    --hidden-import lxml._elementpath ^
    --hidden-import engines._scrapy_worker ^
    launcher.py

echo [4/4] Tamamlandi!
echo Uygulama hazir: dist\WebScraperStudio\WebScraperStudio.exe
pause
