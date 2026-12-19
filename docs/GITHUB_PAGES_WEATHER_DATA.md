# Globalne dane ECMWF wyłącznie przez GitHub Pages

## Architektura

Publiczny frontend ATMOSPHERE X jest statyczną stroną GitHub Pages. Nie ma
zewnętrznego API pośredniczącego ani serwera aplikacyjnego. GitHub Actions
pobiera publiczne globalne pola ECMWF, dekoduje GRIB2 i publikuje trzy pliki:

- `data/global-forecast.json` — globalny IFS, termin +3 h;
- `data/global-model-audit.json` — globalne porównanie IFS i AIFS Single,
  ten sam cykl inicjalizacji, wspólny termin +6 h;
- `data/global-forecast-series.json.gz` — skompresowana, 12-klatkowa seria IFS
  od +6 h do +72 h, z krokiem 6-godzinnym.

GitHub Pages serwuje oba pliki jak zwykłe statyczne zasoby. Każdy odwiedzający
pobiera tę samą zawartość. Współrzędne wybrane na mapie są używane wyłącznie
lokalnie do wyszukania najbliższej komórki. Nie są parametrem URL i nie trafiają
do Actions ani do ECMWF.

## Aktualizacja

Workflow `.github/workflows/refresh-global-snapshot.yml`:
- uruchamia się ręcznie lub według harmonogramu 4 razy na dobę;
- pobiera publiczne pola IFS z ECMWF Open Data;
- próbuje pobrać AIFS Single dla dokładnie tego samego cyklu inicjalizacji;
- dekoduje GRIB2 i wybiera regularną próbkę co czwartą komórkę w obu osiach
  natywnej siatki 0,25° (około 1°);
- publikuje JSON-y w repozytorium i aktualizuje je przez commit do gałęzi głównej.

Jeżeli AIFS nie jest dostępny dla wspólnego cyklu, pipeline nie publikuje
porównania ze starymi danymi. Usuwa poprzedni plik audytu, zamiast przedstawiać
niezsynchronizowane modele jako porównanie. Główny snapshot IFS jest
niezależny od opcjonalnego kroku AIFS.

Godziny harmonogramu są przybliżone względem cykli IFS/AIFS i uwzględniają
opóźnienie publikacji danych. Nie jest to gwarancja dostępności ECMWF ani
świeżości prognozy. Workflow można uruchomić ręcznie w zakładce Actions.

## Zawartość danych

### Globalny IFS (+3 h)

- temperatura 2 m;
- wiatr 10 m (prędkość i kierunek);
- opad w przyroście 3-godzinnym;
- średnie promieniowanie krótkofalowe w okresie 3 h;
- zachmurzenie całkowite.

Pierwszy opublikowany plik miał 65 160 komórek i około 2,8 MB JSON.

### Seria prognozy IFS (+6 h do +72 h)

Skompresowany plik zawiera 13 terminów prognozy, co 6 godzin (12 przedziałów), na globalnej
siatce prezentacyjnej około 1°. Dla każdego terminu zapisujemy temperaturę 2 m,
wiatr 10 m (prędkość i kierunek), wektorowy gradient wiatru 10–100 m, opad
za 6 h, średnie promieniowanie za 6 h i zachmurzenie. Ścinanie wiatru jest
obliczane jako moduł różnicy wektorów wiatru na 10 m i 100 m; nie jest to
pionowy profil całej atmosfery ani prognoza turbulencji.

Dane są pakowane jako gzip i rozpakowywane lokalnie w nowoczesnej przeglądarce.
Jeżeli przeglądarka nie obsługuje strumieniowej dekompresji gzip lub cykle
serii i migawki nie są zgodne, interfejs zachowuje migawkę pojedynczego terminu.

### Globalny audyt IFS vs AIFS (+6 h)

Dla wspólnego cyklu i wspólnego terminu porównujemy:
- temperaturę 2 m;
- prędkość wiatru 10 m;
- sumę opadu za 6 h;
- średnie promieniowanie za 6 h;
- zachmurzenie całkowite.

Plik zawiera wartości obu modeli i różnicę AIFS minus IFS dla każdej
wspólnej komórki, a także globalne maksymalne bezwzględne rozbieżności.
Pierwszy wygenerowany plik audytu zawierał 65 160 komórek i około 6,1 MB JSON.

**Ważna normalizacja jednostek:** IFS koduje całkowity opad w metrach, a AIFS
Single v1 w kg m⁻². Generator przelicza IFS przez ×1000, a AIFS przez ×1
(1 kg m⁻² odpowiada 1 mm ekwiwalentu wody). Jednostki pól są zapisywane
w metadanych audytu. Zachmurzenie również jest normalizowane z uwzględnieniem
jednostek pola źródłowego.

### Rozdzielczość

Pliki prezentacyjne są próbkowane do około 1°. Wartości pochodzą z natywnej
siatki ECMWF 0,25°, ale nie stanowią pełnej globalnej prezentacji 0,25°.
Nie interpolujemy brakujących komórek.

## Interfejs przeglądarki

- `ECMWF IFS · +3 h` — globalna warstwa IFS;
- `ECMWF AIFS Single · +6 h` — globalna warstwa AIFS;
- `Rozbieżność AIFS − IFS · +6 h` — symetryczna skala różnic;
- kliknięcie mapy wybiera najbliższą komórkę lokalnie;
- audyt punktowy pokazuje oba modele dla wskazanego punktu, a podsumowanie
  podaje maksymalne rozbieżności w całej globalnej siatce.

Rozbieżność nie jest miarą trafności. Bez niezależnych obserwacji
weryfikacyjnych nie wyznaczamy rankingu modeli, confidence score ani
prawdopodobieństwa.

## Prywatność i sieć

- GitHub Actions pobiera globalne dane ECMWF niezależnie od odwiedzin strony.
- Przeglądarka pobiera te same statyczne pliki dla wszystkich użytkowników.
- Przeglądarka nie wysyła klikniętych współrzędnych, nazw miast ani wyników
  analizy do GitHub Actions lub ECMWF.
- GitHub Pages i infrastruktura GitHub mogą przetwarzać standardowe metadane
  połączenia, w tym IP. Nie jest to anonimowość sieciowa.
- Repozytorium nie dodaje cookies, analytics, telemetry, kont ani historii
  lokalizacji.

## Licencja i atrybucja

Publiczny podzbiór ECMWF IFS i AIFS Open Data jest udostępniany na CC BY 4.0
wraz z Terms of Use. Komercyjne wykorzystanie i redystrybucja są dopuszczone
przy zachowaniu atrybucji. Oba JSON-y zawierają źródło, copyright, link do
licencji, informację o modyfikacjach i disclaimer ECMWF.

Źródła:
- https://www.ecmwf.int/en/forecasts/datasets/open-data
- https://apps.ecmwf.int/datasets/licences/general/
- https://confluence.ecmwf.int/spaces/FCST/pages/496875126/Implementation+of+AIFS+Single+v1
- https://creativecommons.org/licenses/by/4.0/

## Ograniczenia

To są globalne pola próbkowane do około 1°, a nie pełna natywna siatka 0,25°
w przeglądarce, radar ani nowcasting. Seria czasowa obejmuje 13 terminów IFS
(+0 h do +72 h); porównanie AIFS/IFS jest osobną migawką dla wspólnego terminu
+6 h, a nie pełną 72-godzinną serią porównawczą.
IFS i AIFS są porównywane dla wspólnego cyklu i terminu +6 h. Różnice opisują
rozbieżność prognoz, nie to, który model jest lepszy.
