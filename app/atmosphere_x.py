#!/usr/bin/env python3
"""ATMOSPHERE X — local-only desktop data inspector.

Uses only the Python standard library. No network, telemetry, API calls,
background downloads, or automatic file uploads.
"""
from __future__ import annotations

import csv
import json
import statistics
import tkinter as tk
from datetime import datetime, timezone
try:
    from .atmosphere_engine import (
        derive_observation, rolling_precipitation_mm, time_coverage_summary
    )
    from .data_engine import normalize_observations
    from .risk_calculator import bulk_wind_shear_kmh
except ImportError:  # Direct execution: python app/atmosphere_x.py
    from atmosphere_engine import (
        derive_observation, rolling_precipitation_mm, time_coverage_summary
    )
    from data_engine import normalize_observations
    from risk_calculator import bulk_wind_shear_kmh
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

APP_NAME = "ATMOSPHERE X"
REQUIRED = ("temperature_c", "wind_kmh", "precipitation_mm")
OPTIONAL = (
    "humidity_pct", "timestamp", "pressure_hpa",
    "wind_10m_kmh", "wind_80m_kmh", "wind_120m_kmh", "wind_500m_kmh",
    "solar_radiation_w_m2", "cloud_cover_pct", "soil_moisture_pct",
    "cape_j_kg", "cin_j_kg", "total_column_water_mm",
)


def numeric_values(rows, key):
    values = []
    for row in rows:
        raw = row.get(key)
        if raw in (None, ""):
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if value == value and abs(value) != float("inf"):
            values.append(value)
    return values


def read_dataset(path: Path):
    if path.suffix.lower() == ".json":
        with path.open("r", encoding="utf-8-sig") as handle:
            payload = json.load(handle)
        rows = payload.get("data") if isinstance(payload, dict) else payload
    elif path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
    else:
        raise ValueError("Obsługiwane są wyłącznie pliki CSV i JSON.")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Zbiór musi zawierać niepustą tablicę rekordów.")
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("Każdy rekord musi być obiektem z polami.")

    # Strict allowlist: discard every unrecognized column immediately.
    # This prevents names, emails, IDs, free text and unrelated metadata
    # from being retained in the application's in-memory dataset.
    allowed = set(REQUIRED) | set(OPTIONAL)
    weather_rows = [
        {key: row[key] for key in allowed if key in row}
        for row in rows
    ]
    missing = [key for key in REQUIRED if not numeric_values(weather_rows, key)]
    if missing:
        raise ValueError("Brak wymaganych pól liczbowych: " + ", ".join(missing))
    return normalize_observations(weather_rows)["observations"]


class AtmosphereApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME + " — Local Desktop")
        self.geometry("920x680")
        self.minsize(720, 520)
        self.configure(bg="#07111c")
        self.rows = []
        self._style()
        self._build()

    def _style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background="#07111c")
        style.configure("Panel.TFrame", background="#0d1b2a")
        style.configure("TLabel", background="#07111c", foreground="#eaf4f8",
                        font=("Segoe UI", 10))
        style.configure("Muted.TLabel", foreground="#91a9b8")
        style.configure("Title.TLabel", font=("Segoe UI", 25, "bold"),
                        foreground="#62e5d0")
        style.configure("TButton", padding=9)
        style.configure("Treeview", background="#0d1b2a", foreground="#eaf4f8",
                        fieldbackground="#0d1b2a", rowheight=27)
        style.configure("Treeview.Heading", background="#102337",
                        foreground="#62e5d0", font=("Segoe UI", 9, "bold"))

    def _build(self):
        root = ttk.Frame(self, padding=22)
        root.pack(fill="both", expand=True)
        ttk.Label(root, text="ATMOSPHERE X", style="Title.TLabel").pack(anchor="w")
        ttk.Label(root, text="ATMOSPHERIC INTELLIGENCE ENGINE  /  LOCAL DESKTOP",
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 14))
        banner = ttk.Frame(root, style="Panel.TFrame", padding=12)
        banner.pack(fill="x", pady=(0, 14))
        ttk.Label(banner, text="● OFFLINE MODE — brak połączeń sieciowych, API i telemetrii",
                  background="#0d1b2a", foreground="#62e5d0").pack(anchor="w")
        actions = ttk.Frame(root)
        actions.pack(fill="x", pady=(0, 14))
        ttk.Button(actions, text="Wczytaj lokalny CSV / JSON",
                   command=self.load_file).pack(side="left")
        ttk.Button(actions, text="Zapisz raport", command=self.save_report).pack(
            side="left", padx=8)
        ttk.Button(actions, text="Wyczyść", command=self.clear).pack(side="left")
        self.file_label = ttk.Label(root, text="Nie wczytano danych.",
                                    style="Muted.TLabel")
        self.file_label.pack(anchor="w", pady=(0, 12))
        cards = ttk.Frame(root)
        cards.pack(fill="x", pady=(0, 12))
        self.metric_labels = {}
        for key, title in (("count", "REKORDY"), ("temp", "ŚR. TEMPERATURA"),
                           ("wind", "MAKS. WIATR"), ("rain", "SUMA OPADU")):
            card = ttk.Frame(cards, style="Panel.TFrame", padding=12)
            card.pack(side="left", fill="both", expand=True, padx=(0, 7))
            ttk.Label(card, text=title, background="#0d1b2a",
                      foreground="#91a9b8").pack(anchor="w")
            value = ttk.Label(card, text="—", background="#0d1b2a",
                              foreground="#eaf4f8",
                              font=("Segoe UI", 17, "bold"))
            value.pack(anchor="w", pady=(5, 0))
            self.metric_labels[key] = value
        ttk.Label(root, text="PODSUMOWANIE", foreground="#62e5d0").pack(
            anchor="w", pady=(5, 6))
        self.output = tk.Text(root, height=9, bg="#0d1b2a", fg="#dceaf0",
                              insertbackground="#dceaf0", relief="flat",
                              padx=12, pady=10, wrap="word")
        self.output.pack(fill="both", expand=True)
        self.output.insert("1.0", "Brak danych. Wybierz lokalny plik CSV lub JSON.\n")
        self.output.configure(state="disabled")
        ttk.Label(root, text="Statystyki opisowe, nie prognoza ani ostrzeżenie. "
                             "Sprawdź licencję i prawa do każdego zbioru przed użyciem.",
                  style="Muted.TLabel", wraplength=850).pack(anchor="w", pady=(10, 0))

    def load_file(self):
        filename = filedialog.askopenfilename(
            title="Wybierz lokalny zbiór danych",
            filetypes=[("Dane CSV / JSON", "*.csv *.json"), ("CSV", "*.csv"),
                       ("JSON", "*.json")])
        if not filename:
            return
        path = Path(filename)
        confirm = messagebox.askyesno(
            "Kontrola licencji",
            "Czy sprawdziłeś(-aś) licencję lub zgodę i potwierdzasz, że "
            "pozwala ona na lokalne przetwarzanie tego zbioru?\n\n"
            "Program nie zapisuje odpowiedzi ani danych o użytkowniku.")
        if not confirm:
            return
        try:
            rows = read_dataset(path)
            self.rows = rows
            self.render_stats()
            self.file_label.configure(text=f"Załadowano {len(rows)} rekordów z lokalnego pliku.")
        except Exception as exc:
            messagebox.showerror("Nie można wczytać danych", str(exc))

    def render_stats(self):
        t = numeric_values(self.rows, "temperature_c")
        w = numeric_values(self.rows, "wind_kmh")
        p = numeric_values(self.rows, "precipitation_mm")
        h = numeric_values(self.rows, "humidity_pct")
        mean_t = statistics.fmean(t)
        self.metric_labels["count"].configure(text=str(len(self.rows)))
        self.metric_labels["temp"].configure(text=f"{mean_t:.1f} °C")
        self.metric_labels["wind"].configure(text=f"{max(w):.1f} km/h")
        self.metric_labels["rain"].configure(text=f"{sum(p):.1f} mm")
        lines = [
            "STATYSTYKI OPISOWE — bez prognozy i klasyfikacji ryzyka",
            f"Temperatura: n={len(t)}, min={min(t):.1f} °C, "
            f"średnia={mean_t:.1f} °C, max={max(t):.1f} °C",
            f"Wiatr: n={len(w)}, średnia={statistics.fmean(w):.1f} km/h, "
            f"max={max(w):.1f} km/h",
            f"Opad: n={len(p)}, suma={sum(p):.1f} mm",
        ]
        if h:
            lines.append(f"Wilgotność: n={len(h)}, "
                         f"średnia={statistics.fmean(h):.1f}%")
            physics_rows = []
            for row in self.rows:
                if row.get("temperature_c") in (None, "") or row.get("humidity_pct") in (None, ""):
                    continue
                try:
                    physics_rows.append(derive_observation(row))
                except ValueError:
                    continue
            dew_points = [row["dew_point_c"] for row in physics_rows
                          if "dew_point_c" in row]
            vpds = [row["vapor_pressure_deficit_hpa"] for row in physics_rows
                    if "vapor_pressure_deficit_hpa" in row]
            if dew_points and vpds:
                lines.append(
                    f"Punkt rosy (Magnus): średnia={statistics.fmean(dew_points):.1f} °C; "
                    f"deficyt ciśnienia pary: średnia={statistics.fmean(vpds):.2f} hPa"
                )
        shear_pairs = (
            ("wind_10m_kmh", "wind_120m_kmh", 110.0),
            ("wind_80m_kmh", "wind_500m_kmh", 420.0),
        )
        for lower_key, upper_key, depth in shear_pairs:
            shears = []
            for row in self.rows:
                lower_value = row.get(lower_key)
                upper_value = row.get(upper_key)
                if lower_value in (None, "") or upper_value in (None, ""):
                    continue
                try:
                    shears.append(
                        bulk_wind_shear_kmh(lower_value, upper_value, depth)
                    )
                except ValueError:
                    continue
            if shears:
                lines.append(
                    f"Różnica prędkości wiatru {lower_key}/{upper_key}: "
                    f"średnia={statistics.fmean(shears):.1f} km/h na km "
                    f"(nie jest to ścinanie wektorowe ani diagnoza turbulencji)"
                )
        timed_rain = [
            {"timestamp": row.get("timestamp"),
             "precipitation_mm": row.get("precipitation_mm")}
            for row in self.rows
            if row.get("timestamp") not in (None, "")
            and row.get("precipitation_mm") not in (None, "")
        ]
        if timed_rain:
            try:
                coverage = time_coverage_summary(timed_rain)
                median_interval = coverage["median_interval_minutes"]
                max_gap = coverage["maximum_gap_hours"]
                if median_interval is not None:
                    lines.append(
                        f"Pokrycie czasowe: {coverage['unique_timestamp_count']} "
                        f"unikalnych znaczników; duplikaty: "
                        f"{coverage['duplicate_timestamp_count']}; "
                        f"mediana odstępu: {median_interval:.1f} min; "
                        f"największa przerwa: {max_gap:.2f} h"
                    )
                else:
                    lines.append("Pokrycie czasowe: tylko jeden unikalny czas obserwacji.")

                for hours in (1, 3, 6, 24):
                    totals = rolling_precipitation_mm(timed_rain, hours)
                    maximum = max((value for _, value in totals), default=0.0)
                    lines.append(
                        f"Największa suma krocząca opadu ({hours} h): {maximum:.1f} mm"
                    )
            except ValueError:
                lines.append(
                    "Sumy kroczące opadu: niedostępne — sprawdź format czasu "
                    "i wartości opadu."
                )
        lines += [
            "",
            "DANE I PRYWATNOŚĆ",
            "Potwierdzenie licencji służy wyłącznie do odblokowania importu; "
            "odpowiedź nie jest zapisywana.",
            "Program nie zbiera danych osobowych, identyfikatorów ani "
            "informacji o aktywności użytkownika.",
            "",
            "Ograniczenia: poprawność, reprezentatywność, jednostki i "
            "czas danych wymagają niezależnej kontroli. Nie wyznaczono "
            "prawdopodobieństw ani ostrzeżeń.",
        ]
        self._set_output("\n".join(lines))

    def _set_output(self, text):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.configure(state="disabled")

    def save_report(self):
        if not self.rows:
            messagebox.showinfo("Brak danych", "Najpierw wczytaj zbiór danych.")
            return
        target = filedialog.asksaveasfilename(
            title="Zapisz raport lokalnie", defaultextension=".txt",
            filetypes=[("Raport tekstowy", "*.txt")],
            initialfile="atmosphere-x-report.txt")
        if not target:
            return
        report = self.output.get("1.0", "end").strip()
        Path(target).write_text(
            APP_NAME + " — raport lokalny\n"
            + datetime.now(timezone.utc).isoformat() + "\n\n" + report + "\n",
            encoding="utf-8")
        messagebox.showinfo("Zapisano", "Raport zapisano lokalnie.")

    def clear(self):
        self.rows = []
        self.file_label.configure(text="Nie wczytano danych.")
        for label in self.metric_labels.values():
            label.configure(text="—")
        self._set_output("Brak danych. Wybierz lokalny plik CSV lub JSON.")


if __name__ == "__main__":
    AtmosphereApp().mainloop()
