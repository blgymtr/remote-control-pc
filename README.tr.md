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

- Ekranı canlı yayınlar. Yalnızca değişen parçalar JPEG olarak gider, mobil veride de akıcıdır. Kalite otomatik ayarlanır.
- Telefondaki dokunmaları fare ve klavyeye çevirir: tıklama, sürükleme, iki parmakla kaydırma ve sağ tık, iOS klavyesiyle yazma, kısayol tuşları.
- Yakınlaştırma, döndürme (telefonun döndürme kilidi açıkken de), birden çok ekran arasında geçiş.
- Kimin erişebileceğini bir yönetim panelinden yönetirsiniz: tek kullanımlık kod ya da QR, "Tam kontrol" ya da "Yalnız izleme" yetkisi, süre sınırı, anında iptal.
- Biri bağlıyken bilgisayar ekranının üstünde bir bant görünür. Bant kimin bağlı olduğunu gösterir ve "Bağlantıyı kes" düğmesi taşır.
- Arayüz Türkçe ve İngilizcedir.

## Ne yapamaz

- Bilgisayar kilitliyken ya da UAC onay penceresi açıkken ekranı alamaz ve girdi gönderemez. Windows bunu güvenlik için engeller.
- Uyuyan bilgisayarı uyandıramaz. Ajan çalışırken bilgisayarın uykuya geçmesini engeller.
- Ses aktarmaz, dosya aktarmaz.
- Tailscale olmadan çalışmaz. Telefonda ve bilgisayarda aynı Tailscale ağı gerekir.
- Yalnızca Windows bilgisayarı yönetir. Telefon tarafı herhangi bir güncel tarayıcıdır (iPhone Safari ve Android Chrome).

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
| Windows açılışında başlat | Oturum açılınca panelsiz başlar. Bir kez Windows (UAC) onayı ister. Yönetici yetkisi, Görev Yöneticisi gibi yönetici pencerelerinin de uzaktan kullanılabilmesi içindir |
| Çıkış | Ajanı kapatır |

Biri bağlıyken simgenin köşesinde turuncu bir nokta çıkar.

### 3. Telefon

1. Panelde **Erişim kodu oluştur** ile bir kod üretin. Kod bir kez gösterilir.
2. Telefonda Tailscale açıkken QR'ı kamerayla okutun. Adres kod dolu olarak açılır, cihaza bir ad verip **Kodu doğrula**'ya dokunun. QR yoksa adresi Safari'de açıp kodu elle yazın.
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

Her iki modda: sıkıştırarak ya da `−`/`+` ile yakınlaştır, **Sığdır** ile geri dön, **Döndür** ile ekranı yatay oku. Üç parmakla dokunmak araç çubuğunu gizler. Dil tarayıcının dilinden seçilir; **Ayarlar → Dil · Language** ile değişir.

## Başkasına erişim vermek

Kişinin önce bilgisayarınıza Tailscale üzerinden ulaşabilmesi gerekir. Tailscale panelinde makineyi **Share** ile o kişinin hesabına paylaşın, sonra ona bir kod verin. Paylaşılan kişiye Tailscale erişim kurallarında (ACL) yalnızca bu makinenin 443 portunu açmanız önerilir; böylece bilgisayardaki başka servisleri göremez.

## Güvenlik

1. **Ağa kapalı ajan.** Ajan yalnızca `127.0.0.1` dinler (47800 telefon, 47801 yönetim). Ev ağından bile doğrudan ulaşılamaz. Dışarıdan tek yol `tailscale serve`: yalnızca sizin Tailscale ağınız, geçerli HTTPS sertifikası.
2. **Funnel reddi.** İnternete açık Tailscale Funnel istekleri reddedilir; Funnel açıksa simge uyarır.
3. **Host ve Origin denetimi.** Bilinmeyen adresle gelen istekler (DNS rebinding) ve yabancı sitelerden gelen istekler reddedilir.
4. **Erişim kodları.** 80 bit rastgele, tek kullanımlık, süreli. Diskte yalnızca HMAC özeti durur. QR'daki kod adresin `#` kısmındadır, sunucuya gitmez ve sayfa onu hemen adresten siler. Kod kullanılınca cihaza 256 bit anahtar verilir (HttpOnly, Secure, SameSite=Strict çerez).
5. **Yetki ayrımı.** "Tam kontrol" ya da "Yalnız izleme". İzleme yetkisindeki cihazdan gelen girdi sunucuda yok sayılır.
6. **Kaba kuvvet kilidi.** Aynı kaynaktan 5 yanlış kodda 60 sn bekleme, her ihlalde ikiye katlanır (en çok 64 dk). Toplamda 20 hatalı denemede herkes için kilit.
7. **Anında iptal.** Panelden kaldırılan cihaz o an atılır. Boşta kalan bağlantı 30 dk sonra kapanır.
8. **Görünür bağlantı.** Bilgisayar ekranındaki bant uzak yayına girmez.
9. **Sızıntısız arayüz.** Fontlar dahil her şey yerel. Dış sunucuya tek istek gitmez. Katı CSP, `no-referrer`, `no-store`, çerçeveleme yasak.
10. **Denetim kaydı.** Eşleşme, bağlanma, yanlış kod ve reddedilen istekler kaydedilir. Kod ve anahtar asla kaydedilmez. Ayar klasörü (`%APPDATA%\RemoteControlYourPC`) yalnızca sizin Windows kullanıcınıza açıktır.

## Kaynaktan çalıştırma ve derleme

```powershell
python -m pip install -r requirements.txt
python agent\uygulama.py          # görev çubuğu simgeli uygulama
python agent\rcp.py --panel       # ya da simgesiz, konsolda (Başlat.bat)
```

Simgesiz çalıştırmada telefon adresini açmak için `kurulum\tailscale-ac.ps1`, Windows açılışında başlatmak için yönetici PowerShell'de `kurulum\otomatik-baslat.ps1` kullanılır.

Exe derlemek için:

```powershell
python -m pip install pyinstaller
python araclar\exe_derle.py       # çıktı: dist\RemotePC.exe
```

Yapı: `agent/` Python ajanı (aiohttp sunucu, ekran yakalama, girdi, güvenlik, görev çubuğu), `web/` telefon arayüzü ve yönetim paneli (çerçevesiz düz JS), `kurulum/` simgesiz kullanım için betikler, `araclar/` derleme yardımcıları.

## Lisans

MIT
