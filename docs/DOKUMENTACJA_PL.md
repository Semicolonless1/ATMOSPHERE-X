# ATMOSPHERE X — Dokumentacja

ATMOSPHERE X jest eksperymentalnym, lokalnym narzędziem do analizy opisowej danych meteorologicznych. Aktualna wersja nie jest modelem prognozującym ani systemem ostrzegania.

## Zakres aplikacji

- Interfejs przeglądarkowy: `index.html`.
- Aplikacja desktopowa: `app/atmosphere_x.py` (Python 3.10+ i Tkinter).
- Import wyłącznie lokalnych plików CSV i JSON.
- Statystyki opisowe temperatury, wiatru, opadów i opcjonalnie wilgotności.
- Lokalny eksport raportu tekstowego w aplikacji desktopowej.

## Bezwzględna polityka danych

ATMOSPHERE X nie zbiera danych użytkowników. Nie ma kont, profili, identyfikatorów, telemetrii, analityki, trackingu, cookies ani połączeń API. Nie przesyła plików, wyników ani informacji o urządzeniu.

Importery stosują ścisłą listę dozwolonych pól meteorologicznych. Pozostałe kolumny, metadane JSON, nazwy, adresy e-mail i identyfikatory są odrzucane. Dane są przetwarzane lokalnie. Potwierdzenie licencji jest jednorazowe i nie jest zapisywane.

Szczegóły: [Polityka prywatności](PRIVACY.md) oraz [Polityka bezpieczeństwa](../SECURITY.md).

## Format danych

Wymagane pola liczbowe:
- `temperature_c` — stopnie Celsjusza;
- `wind_kmh` — km/h;
- `precipitation_mm` — mm.

Opcjonalne pola meteorologiczne: `humidity_pct` — procent, `timestamp` — czas obserwacji ISO-8601, `pressure_hpa` — hPa. Pozostałe kolumny, w tym metadane osobowe, są odrzucane.

## Rdzeń fizyczny

  `app/atmosphere_engine.py` udostępnia deterministyczne obliczenia ciśnienia pary nasyconej, punktu rosy, deficytu ciśnienia pary wodnej oraz kroczących sum opadu dla okien czasowych. Sumy zakładają, że wartość opadu w rekordzie jest przyrostem przypisanym do czasu obserwacji. Braków danych nie interpoluje się. To obliczenia diagnostyczne, nie progi powodziowe ani prognozy.

## Testy lokalne

```bash
python -m unittest discover -s tests -v
```

Testy nie wymagają zewnętrznych usług ani dodatkowych pakietów. Nie uruchamiamy CI ani zewnętrznych buildów.

## Ograniczenia

Aplikacja oblicza wyłącznie statystyki opisowe. Nie generuje prognoz, prawdopodobieństw, ostrzeżeń ani zgód bezpieczeństwa. Dane i ich licencje muszą zostać sprawdzone przez użytkownika przed importem.

Zobacz [architekturę](ARCHITECTURE.md), [instrukcję budowania](../packaging/BUILDING.md) i [README](../README.md).


Równania, zakresy stosowalności i założenia obliczeń opisano w [dokumentacji fizycznej](PHYSICS.md).
