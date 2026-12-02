# remote-control-your-pc

[English](README.md) · **Türkçe**

Windows bilgisayarını telefondan kontrol et: ekranı canlı gör, imleci sür, tıkla, yaz, kaydır.
Spor salonunda, mobil veride, evin dışında çalışır. Bilgisayar internete açılmaz, görüntü hiçbir sunucudan geçmez ve hiçbir yerde saklanmaz.

<p>
  <img src="docs/phone-landscape-tr.png" alt="Telefonda yatay yayın" width="640">
  <img src="docs/phone-tr.png" alt="Telefonda dikey yayın" width="200">
</p>

## Neden yapıldı

Evdeki bilgisayarda bir indirmeye, bir render'a ya da açık kalan bir pencereye dışarıdan bakmak istedim. Hazır uzak masaüstü uygulamaları ya bilgisayarı internete açıyor ya da görüntüyü kendi sunucularından geçiriyor ve hesap istiyor. Bu proje ikisini de yapmıyor: telefon ile bilgisayar yalnızca kendi Tailscale ağınız üzerinden, uçtan uca şifreli konuşur.

## Ne yapar

- Ekranı H.264 video olarak canlı yayınlar (dxcam ile hızlı yakalama, NVENC donanım ya da x264 yazılım kodlama, telefonda WebCodecs ile çözme). Mobil veride akıcıdır, kalite otomatik ayarlanır. Videoyu çözemeyen telefonda yayın kendiliğinden JPEG'e döner; **Ayarlar → Görüntü aktarımı** ile de seçebilirsiniz.
- Bilgisayarın sesini telefonda çalar: üst çubuktaki hoparlör düğmesine dokunun (Opus; iOS 26 öncesinde PCM). Dinlerken bilgisayardaki şeritte "ses dinliyor" görünür.
- Dosyayı iki yönde taşır: telefondan bilgisayara (İndirilenler klasörüne, "internetten indirildi" işaretiyle) ve bilgisayardan telefona (klasör gezgini). Yalnızca tam kontrol rolü.
- Telefondaki dokunmaları fare ve klavyeye çevirir: tıklama, sürükleme, iki parmakla kaydırma ve sağ tık, iOS klavyesiyle yazma, kısayol tuşları. Üç parmakla sağa/sola kaydırmak Alt+Tab, yukarı kaydırmak Win+Tab'dır.
- Ekranın sağında hızlı düğmeler: parlaklık artır/azalt (dizüstü panel ve DDC/CI destekli monitör), sol tık, sağ tık, yukarı/aşağı kaydır.
- Yakınlaştırma, döndürme (telefonun döndürme kilidi açıkken de), birden çok ekran arasında geçiş.
- Kimin erişebileceğini bir yönetim panelinden yönetirsiniz: tek kullanımlık kod ya da QR, "Tam kontrol" ya da "Yalnız izleme" yetkisi, süre sınırı, anında iptal. QR okutulunca telefonda bir onay ekranı çıkar: bilgisayarın adı, kalıcı kimlik kodu ve adres gösterilir; kodu yönetim panelindekiyle karşılaştırın. **Hayır** kodu iptal eder, oturum açılmaz; **Evet** bağlanır.
- Biri bağlıyken bilgisayar ekranının üstünde bir bant görünür. Bant kimin bağlı olduğunu gösterir ve "Bağlantıyı kes" düğmesi taşır.
- Arayüz Türkçe ve İngilizcedir.

## Ne yapamaz

- Bilgisayar kilitliyken ya da UAC onay penceresi açıkken ekranı alamaz ve girdi gönderemez. Windows bunu güvenlik için engeller.
- Uyuyan bilgisayarı uyandıramaz. Ajan çalışırken bilgisayarın uykuya geçmesini engeller.
- Ses ve dosya yalnızca telefonun kendi oturumuna gider: bilgisayarda hiçbir şey kaydedilmez, "Yalnız izleme" cihazlarına dosya erişimi verilmez.
- Tailscale olmadan çalışmaz. Telefonda ve bilgisayarda aynı Tailscale ağı gerekir.
- Yalnızca Windows bilgisayarı yönetir. Telefon tarafı herhangi bir güncel tarayıcıdır (iPhone Safari ve Android Chrome).

<p>
  <img src="docs/qr-confirm-tr.png" alt="QR okutulunca bağlantı onay ekranı" width="200">
  <img src="docs/files-tr.png" alt="Dosya paneli: bilgisayara gönder, bilgisayara göz at" width="200">
</p>

<img src="docs/panel-tr.png" alt="Yönetim paneli (örnek veri)" width="720">

*Görüntülerdeki adlar, adresler ve masaüstü uydurmadır.*

## Kurulum

### 1. Tailscale

1. Tailscale'i bilgisayara ve telefona kurun, ikisinde de aynı hesapla giriş yapın: https://tailscale.com/download
2. Tailscale yönetim panelinde **DNS → MagicDNS** ve **HTTPS Certificates** açık olsun.

### 2. Bilgisayar: RemotePC.exe

1. `RemotePC.exe`'yi [Releases](../../releases) sayfasından indirin (ya da aşağıdaki gibi kendiniz derleyin) ve bir klasöre koyun.
2. Çalıştırın. Görev çubuğunun sağında (saat yanında) simgesi çıkar ve yönetim paneli tarayıcıda açılır.
3. Uygulama `tailscale serve` ayarını kendisi yapar. Simgenin menüsünde telefon adresi `https://<bilgisayar>.<ağ>.ts.net` olarak görünür. İlk seferde Tailscale serve için onay isterse, menüdeki uyarıya ve panele bakın.

Simgeye sağ tıklayınca açılan menü:

| Seçenek | Ne yapar |
|---|---|
| Telefon: https://… | Telefonun gireceği adres (bilgi) |
| Yönetim panelini aç | Kod üretme ve cihaz yönetimi. Simgeye sol tıklamak da açar |
| Telefon adresini kopyala | Adresi panoya kopyalar |
| Tüm bağlantıları kes | Bağlı herkesi o an atar |
| Windows açılışında başlat | Oturum açılınca panelsiz başlar. Normal kullanıcı yetkisiyle çalışır, UAC onayı istemez. Yönetici olarak açılmış pencereler (Görev Yöneticisi gibi) uzaktan kullanılamaz. v1.1.0 ya da öncesinde açtıysanız yeni ayara geçmek için bir kez kapatıp açın |
| Çıkış | Ajanı kapatır |

Biri bağlıyken simgenin köşesinde turuncu bir nokta çıkar.

### 3. Telefon

1. Panelde **Erişim kodu oluştur** ile bir kod üretin. Kod bir kez gösterilir.
2. Telefonda Tailscale açıkken QR'ı kamerayla okutun. Bir onay ekranı bilgisayarın adını, kimlik kodunu ve adresi gösterir: kodun yönetim panelindekiyle aynı olduğunu görüp **Evet, bağlan**'a dokunun (**Hayır** kodu iptal eder). Cihaza bir ad verip **Kodu doğrula**'ya dokunun. QR yoksa adresi Safari'de açıp kodu elle yazın.
3. Safari'de **Paylaş → Ana Ekrana Ekle**. Artık uygulama gibi tam ekran açılır ve yeniden kod istemez (oturum süresi bitene kadar).
4. Telefonda Tailscale bağlı kalsın: iOS VPN'i kendiliğinden kapatabilir (ağ değişimi, düşük güç modu, uygulamanın kapanması). Tailscale uygulamasında **VPN On Demand** ayarını açın; kendiliğinden yeniden bağlanır. Bilgisayara ulaşılamazsa sayfa bunu söyler ve Tailscale dönünce kendiliğinden bağlanır.

## Telefonda kullanım

| Fare modu | Dokun modu |
|---|---|
| Kaydır: imleci gezdir | Dokun: oraya tıkla |
| Dokun: sol tık | Basılı tut: sağ tık |
| Basılı tut + kaydır: sürükle | Sürükle: sürükle-bırak |
| İki parmakla dokun: sağ tık | İki parmakla dokun: sağ tık |
| İki parmakla kaydır: tekerlek | İki parmakla kaydır: tekerlek |

Her iki modda: sıkıştırarak ya da `−`/`+` ile yakınlaştır, **Sığdır** ile geri dön, **Döndür** ile ekranı yatay oku. Üç parmakla dokunmak araç çubuğunu gizler; üç parmakla sağa/sola kaydırmak Alt+Tab, yukarı kaydırmak Win+Tab'dır. Dil tarayıcının dilinden seçilir; **Ayarlar → Dil · Language** ile değişir.

## Başkasına erişim vermek

Kişinin önce bilgisayarınıza Tailscale üzerinden ulaşabilmesi gerekir. Tailscale panelinde makineyi **Share** ile o kişinin hesabına paylaşın, sonra ona bir kod verin. Paylaşılan kişiye Tailscale erişim kurallarında (ACL) yalnızca bu makinenin 443 portunu açmanız önerilir; böylece bilgisayardaki başka servisleri göremez.

## Güvenlik

1. **Ağa kapalı ajan.** Ajan yalnızca `127.0.0.1` dinler (47800 telefon, 47801 yönetim). Ev ağından bile doğrudan ulaşılamaz. Dışarıdan tek yol `tailscale serve`: yalnızca sizin Tailscale ağınız, geçerli HTTPS sertifikası.
2. **Funnel reddi.** İnternete açık Tailscale Funnel istekleri reddedilir; Funnel açıksa simge uyarır.
3. **Host ve Origin denetimi.** Bilinmeyen adresle gelen istekler (DNS rebinding) ve yabancı sitelerden gelen istekler reddedilir.
4. **PC bilgisi yalnız geçerli koda.** Bilgisayarın adı ve kimlik kodu yalnızca geçerli, kullanılmamış bir koda cevap olarak verilir (QR onay ekranı); başkası öğrenemez.
5. **Erişim kodları.** 80 bit rastgele, tek kullanımlık, süreli. Diskte yalnızca HMAC özeti durur. QR'daki kod adresin `#` kısmındadır, sunucuya gitmez ve sayfa onu hemen adresten siler. Kod kullanılınca cihaza 256 bit anahtar verilir (HttpOnly, Secure, SameSite=Strict çerez).
6. **Yetki ayrımı.** "Tam kontrol" ya da "Yalnız izleme". İzleme yetkisindeki cihazdan gelen girdi sunucuda yok sayılır.
7. **Kaba kuvvet kilidi.** Aynı kaynaktan 5 yanlış kodda 60 sn bekleme, her ihlalde ikiye katlanır (en çok 64 dk). Toplamda 20 hatalı denemede herkes için kilit.
8. **Anında iptal.** Panelden kaldırılan cihaz o an atılır. Boşta kalan bağlantı 30 dk sonra kapanır.
9. **Görünür bağlantı.** Bilgisayar ekranındaki bant uzak yayına girmez.
10. **Sızıntısız arayüz.** Fontlar dahil her şey yerel. Dış sunucuya tek istek gitmez. Katı CSP, `no-referrer`, `no-store`, çerçeveleme yasak.
11. **Denetim kaydı.** Eşleşme, bağlanma, yanlış kod ve reddedilen istekler kaydedilir. Kod ve anahtar asla kaydedilmez. Ayar klasörü (`%APPDATA%\RemoteControlYourPC`) yalnızca sizin Windows kullanıcınıza açıktır.
12. **Bağlantı sınırı.** Cihaz başına en çok 2, toplamda 6 bağlantı.
13. **Yönetim bağlantısı.** Yönetim bağlantısı tek kullanımlıktır; panel oturumu çerezde değil sekme belleğinde tutulur.
14. **Tailscale hesap izin listesi.** İsteğe bağlı: yalnızca listelediğiniz Tailscale hesapları bağlanabilir (ayar dosyasında `izinli_tailscale_hesaplari`).
15. **Sınırlı eşleştirme cezası.** Yanlış kod cezası sınırlıdır; kimse eşleştirmeyi kilitleyip sizi dışarıda bırakamaz.
16. **Güvenli dosya adı ve yolu.** Dosya adlarındaki yön ve denetim karakterleri temizlenir; UNC, ADS (alternatif veri akışı) ve aygıt yolları reddedilir.
17. **Tam System32 yolu.** Windows araçları PATH'te aranmadan tam System32 yoluyla çağrılır.
18. **Sabit bağımlılıklar.** Bağımlılık sürümleri sabitlenmiştir.

## Kaynaktan çalıştırma ve derleme

```powershell
python -m pip install -r requirements.txt   # av, dxcam, PyAudioWPatch, screen-brightness-control dahil
python agent\uygulama.py          # görev çubuğu simgeli uygulama
python agent\rcp.py --panel       # ya da simgesiz, konsolda (Başlat.bat)
```

Simgesiz çalıştırmada telefon adresini açmak için `kurulum\tailscale-ac.ps1`, Windows açılışında başlatmak için `kurulum\otomatik-baslat.ps1` kullanılır.

Exe derlemek için:

```powershell
python -m pip install pyinstaller
python araclar\exe_derle.py       # çıktı: dist\RemotePC.exe
```

Yapı: `agent/` Python ajanı (aiohttp sunucu, ekran yakalama, girdi, güvenlik, görev çubuğu), `web/` telefon arayüzü ve yönetim paneli (çerçevesiz düz JS), `kurulum/` simgesiz kullanım için betikler, `araclar/` derleme yardımcıları.

## Lisans

MIT
