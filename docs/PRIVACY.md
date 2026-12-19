# Prywatność i przetwarzanie danych — ATMOSPHERE X

## Zasada

ATMOSPHERE X nie dodaje kont, identyfikatorów, danych kontaktowych, historii aktywności, telemetrii ani profili. Publiczna wersja GitHub Pages pobiera jeden statyczny globalny snapshot ECMWF, identyczny dla wszystkich odwiedzających. Współrzędne kliknięte na mapie są używane wyłącznie w przeglądarce. GitHub może przetwarzać standardowe metadane połączenia, w tym IP.

## Czego aplikacja nie robi

- Nie tworzy kont, profili ani identyfikatorów użytkowników.
- Nie używa analityki, reklam, cookies, fingerprintingu ani telemetrii.
- Nie wysyła danych użytkownika do ECMWF: współrzędnych, nazw miast, plików ani wyników analizy.
- Nie korzysta z geokodera, lokalizacji przeglądarki ani historii lokalizacji.
- Nie wysyła importowanych plików CSV/JSON ani raportów do żadnego serwera.
- Nie wykonuje aktualizacji aplikacji ani instalacji zależności w tle.
- GitHub Actions wykonuje wyłącznie cykliczne pobranie i konwersję publicznych globalnych danych pogodowych. Nie przetwarza danych odwiedzających.

## Publiczna wersja GitHub Pages

1. Przeglądarka pobiera statyczne pliki `data/global-forecast.json` (IFS) i
   `data/global-model-audit.json` (IFS/AIFS) z tej samej witryny GitHub Pages.
   Każdy odwiedzający pobiera te same globalne zasoby, bez parametrów query
   zawierających lokalizację.
2. Kliknięcie mapy i wyszukanie najbliższej komórki około 1° odbywa się w
   pamięci przeglądarki. Współrzędne nie opuszczają urządzenia.
3. GitHub Actions odświeża globalny snapshot według harmonogramu. Pobiera
   globalne dane ECMWF z infrastruktury GitHub Actions, a następnie zapisuje
   gotowy statyczny plik w repozytorium. Nie otrzymuje lokalizacji odwiedzających.
4. ECMWF widzi połączenie z runnera GitHub Actions, nie współrzędne ani IP
   odwiedzającego stronę.
5. GitHub Pages i jego infrastruktura mogą przetwarzać standardowe metadane
   połączenia odwiedzającego, w tym IP. Nie jest to gwarancja anonimowości.

## Tryb prywatności interfejsu webowego

Publiczny dashboard działa w trybie ograniczonych połączeń zewnętrznych:
- wyszukiwarka przyjmuje wyłącznie współrzędne; nazwy miast i adresy nie są wysyłane do geokodera;
- z interfejsu usunięto zewnętrzną mapę uliczną, MapLibre ładowane z unpkg oraz kafelki OpenFreeMap;
- mapa pogodowa korzysta z lokalnego pliku Natural Earth i statycznych danych projektu;
- w kodzie interfejsu nie ma integracji analitycznych ani typowych API telemetrycznych.

Pozostają żądania HTTP(S) do hostingu GitHub Pages w celu pobrania strony, lokalnego podkładu mapy i statycznych plików pogodowych. Hosting może widzieć standardowe metadane połączenia, np. adres IP i żądany zasób. Ta zmiana ogranicza przekazywanie danych wpisywanych przez użytkownika, ale nie usuwa logów infrastruktury hostingowej ani metadanych sieciowych.

## Lokalny podkład kartograficzny

Interaktywna mapa webowa korzysta wyłącznie z plików wektorowych zapisanych
w repozytorium: Natural Earth 1:110m land, granice państw oraz wybrane
miejscowości. Dane Natural Earth są udostępniane jako public domain. Nie są
ładowane zewnętrzne kafelki, geokoder ani biblioteka mapowa. Rysowanie, zoom,
przesuwanie, etykiety i wybór punktu odbywają się w przeglądarce. Pliki mapy
są pobierane z tego samego hostingu co aplikacja; hosting widzi standardowe
żądania zasobów, ale wybrane współrzędne nie są przekazywane w adresie URL
ani w treści żądania.

Mapa ma charakter orientacyjny (skala 1:110m), nie jest mapą nawigacyjną
ani szczegółową mapą ulic. Nie zawiera adresów, numerów budynków ani tras.

## Tryb offline

W trybie offline aplikacja przetwarza syntetyczne dane demonstracyjne i lokalny
plik CSV/JSON wybrany przez użytkownika na jego urządzeniu. Nie wykonuje
połączeń sieciowych.

## Oddzielny tryb lokalny (desktop / research)

Użytkownik może ręcznie wpisać szerokość i długość geograficzną i uruchomić pobranie prognozy. W tym trybie:

1. Przeglądarka wysyła współrzędne wyłącznie do lokalnego serwera działającego na tym samym urządzeniu pod adresem 127.0.0.1.
2. Lokalny serwer pobiera z publicznego ECMWF Open Data wybrane globalne pola prognozy IFS, a na żądanie także AIFS Single dla tego samego cyklu inicjalizacji (parametry i kroki czasowe), bez dodawania współrzędnych lub nazwy miasta do żądań.
3. Plik GRIB2 jest dekodowany na urządzeniu. Lokalnie wybierany jest najbliższy punkt siatki, a na żądanie wycinany jest również regionalny fragment natywnej siatki modelu (promień geodezyjny 120 km). Współrzędne nie są przekazywane do ECMWF.
4. Globalny plik prognozy może zostać zapisany w lokalnej pamięci podręcznej na maksymalnie 30 minut. W pamięci podręcznej nie zapisuje się współrzędnych użytkownika.
5. Lokalny serwer wiąże się wyłącznie z 127.0.0.1 i nie udostępnia API w sieci lokalnej. Nie zapisuje ścieżek żądań w logach.

ECMWF otrzymuje zwykłe żądania HTTP o wybrane globalne pola IFS/AIFS i może widzieć adres IP urządzenia, z którego pobierane są dane. Aplikacja nie wysyła do ECMWF współrzędnych, ale nie obiecuje anonimowości ani braku technicznych logów po stronie dostawcy. Użytkownik może wyłączyć tryb live, zatrzymując lokalny serwer.

Tryb ECMWF nie zawiera geokodowania nazw miast. Wpisywane są wyłącznie współrzędne. Ten lokalny bridge jest osobną ścieżką desktop/research. Publiczna wersja GitHub Pages nie używa go i pobiera statyczny snapshot opisany wyżej.

## Dane meteorologiczne

Importer zachowuje wyłącznie pola meteorologiczne z jawnej listy. Wszystkie pozostałe kolumny i metadane — w tym nazwy, adresy e-mail i identyfikatory — są odrzucane. Dane meteorologiczne pobrane z ECMWF są przetwarzane lokalnie i wyświetlane z wymaganą atrybucją CC BY 4.0.

## Kontrola licencji

Przed użyciem zewnętrznego źródła należy sprawdzić licencję danych, warunki dostępu do konkretnej usługi, prawo do użycia komercyjnego, wymagane oznaczenia oraz licencje zależności. Darmowa licencja danych nie oznacza automatycznie, że bezpłatny endpoint usługowy jest dopuszczony do zastosowań komercyjnych.

## Granice tej deklaracji

Polityka opisuje kod aplikacji ATMOSPHERE X utrzymywany w tym repozytorium. Nie oznacza, że sam hosting GitHub, ECMWF lub przeglądarka internetowa nie prowadzą własnych, niezależnych logów technicznych. Strona statyczna może być serwowana przez dostawcę hostingu, który działa poza kontrolą aplikacji.

Starsze prototypy i notebooki w repozytorium nie są automatycznie objęte audytem tylko dlatego, że ta polityka istnieje. Nie należy ich uruchamiać ani dystrybuować jako części wydania ATMOSPHERE X, dopóki nie przejdą osobnego przeglądu.

## Weryfikacja

Kontrole prywatności uruchamiaj lokalnie, bez sieci:

```bash
python -m unittest discover -s tests -v
```

GitHub Actions uruchamia ograniczony test kontraktu statycznego pipeline'u oraz generator globalnego snapshotu. Testy te nie przetwarzają żadnych danych odwiedzających.


## Mapa świata i globalna warstwa ECMWF

Podkład Natural Earth `assets/ne_110m_land.geojson` jest zapisany w repozytorium
i ładowany z GitHub Pages. Mapa obsługuje przesuwanie, zoom i wybór punktu.
Warstwa pogodowa korzysta ze statycznych globalnych snapshotów IFS i IFS/AIFS
w `data/global-forecast.json` oraz `data/global-model-audit.json`, publikowanych
przez GitHub Actions. Pola są próbkowane do około 1° z natywnej siatki 0,25°.
Wybór najbliższej komórki oraz wyświetlenie rozbieżności odbywają się lokalnie.
To prognoza modelowa, nie radar obserwacyjny ani mapa ulic.

Pełny opis harmonogramu, schematu i źródła danych znajduje się w
[docs/GITHUB_PAGES_WEATHER_DATA.md](GITHUB_PAGES_WEATHER_DATA.md).
