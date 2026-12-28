import multiprocessing
import os
import sys
import traceback


def get_app_dir() -> str:
    """Veritabanı ve dışa aktarmaların geçici klasör yerine .exe'nin yanında durmasını sağlar."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def main() -> None:
    multiprocessing.freeze_support()
    app_dir = get_app_dir()
    os.chdir(app_dir)

    # 1. Scrapy alt işlemi olarak çağrıldıysa Gradio'yu açmadan sadece taramayı çalıştır
    if len(sys.argv) >= 4 and sys.argv[1] == "--scrapy-worker":
        from engines._scrapy_worker import run_worker
        run_worker(sys.argv[2], sys.argv[3])
        return

    # 2. Normal masaüstü açılışı: Gradio arayüzünü yerel tarayıcıda başlat
    try:
        from app import build_ui

        print("=" * 55)
        print("Web Scraper Studio başlatılıyor...")
        print(f"Veri ve dışa aktarma klasörü: {app_dir}")
        print("Uygulamayı kapatmak için bu pencereyi kapatabilirsiniz.")
        print("=" * 55)

        demo = build_ui()
        demo.launch(
            server_name="127.0.0.1",
            server_port=7860,
            share=False,
            inbrowser=True,
            prevent_thread_lock=False,
        )
    except Exception:
        print("\n[HATA] Uygulama başlatılırken bir sorun oluştu:")
        traceback.print_exc()
        input("\nPencereyi kapatmak için Enter'a basın...")


if __name__ == "__main__":
    main()
