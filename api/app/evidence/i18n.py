"""Report texts (EN / PL / DE / ES). Wording rule: 'evidence to support due diligence', never 'certified'."""
from __future__ import annotations

from typing import Any

LANGS = ("en", "pl", "de", "es")

UI: dict[str, dict[str, str]] = {
    "en": {
        "title": "EUDR pre-audit report",
        "subtitle": "Supplier-plot screening before Due Diligence Statement (DDS) filing",
        "disclaimer": "This report is evidence to support due diligence under Regulation (EU) 2023/1115 (EUDR). "
                      "It is not a certification and does not replace the operator's own due-diligence statement. "
                      "Cut-off results come from the configured data source (see Method); borderline cases are "
                      "listed for field or radar verification.",
        "batch": "Batch", "generated": "Generated", "plots": "Plots screened", "rules": "Rules version",
        "summary": "Summary", "pass": "Pass", "review": "Review", "fail": "Fail",
        "dds_ready": "Ready for DDS (no findings)", "esc_field": "Need field verification",
        "esc_sar": "Need radar (SAR) re-analysis", "exceptions": "Exception list",
        "plot": "Plot", "verdict": "Verdict", "findings": "Findings", "next": "Next step",
        "findings_by_type": "Findings by type", "method": "Method",
        "method_text": "Checks: geometry validity and repair, duplicate and overlap detection (within the batch and "
                       "across suppliers), polygon vs. point rule (4 ha), coordinate precision (6 decimals), "
                       "country plausibility and swapped coordinates, synthetic shapes (circles/squares drawn around "
                       "a centroid), declared vs. computed area, mandatory DDS metadata, and the 31 Dec 2020 "
                       "cut-off check. Results are reproducible: rules and parameters are stored with the batch.",
        "pilot": "Recommended next step",
        "pilot_text": "Field verification with signed GNSS/photo evidence for the plots marked 'field', and radar "
                      "re-analysis for the plots marked 'SAR'. We can scope a paid pilot on the full supplier set.",
        "none": "-", "field": "field", "sar": "SAR", "anon": "Plot identifiers are pseudonymised in this report.",
        "dds_note": "Plots with no findings can be exported as DDS-ready geolocation GeoJSON.",
        "page": "Page",
    },
    "pl": {
        "title": "Raport pre-audytu EUDR",
        "subtitle": "Weryfikacja działek dostawców przed złożeniem oświadczenia o dochowaniu należytej staranności (DDS)",
        "disclaimer": "Niniejszy raport stanowi materiał dowodowy wspierający należytą staranność zgodnie z "
                      "rozporządzeniem (UE) 2023/1115 (EUDR). Nie jest certyfikatem i nie zastępuje własnego "
                      "oświadczenia operatora. Wyniki weryfikacji daty granicznej pochodzą ze skonfigurowanego źródła "
                      "danych (patrz Metoda); przypadki wątpliwe wskazano do weryfikacji terenowej lub radarowej.",
        "batch": "Partia", "generated": "Wygenerowano", "plots": "Przeanalizowane działki",
        "rules": "Wersja reguł", "summary": "Podsumowanie", "pass": "Zgodne", "review": "Do przeglądu",
        "fail": "Niezgodne", "dds_ready": "Gotowe do DDS (bez uwag)", "esc_field": "Wymagają weryfikacji terenowej",
        "esc_sar": "Wymagają analizy radarowej (SAR)", "exceptions": "Lista wyjątków", "plot": "Działka",
        "verdict": "Wynik", "findings": "Uwagi", "next": "Następny krok", "findings_by_type": "Uwagi wg typu",
        "method": "Metoda",
        "method_text": "Kontrole: poprawność i naprawa geometrii, wykrywanie duplikatów i nakładań (w partii i między "
                       "dostawcami), reguła poligon/punkt (4 ha), precyzja współrzędnych (6 miejsc po przecinku), "
                       "wiarygodność kraju i zamienione współrzędne, kształty sztuczne (koła/kwadraty wokół "
                       "centroidu), powierzchnia deklarowana vs. obliczona, obowiązkowe metadane DDS oraz kontrola "
                       "daty granicznej 31.12.2020. Wyniki są powtarzalne: reguły i parametry zapisano z partią.",
        "pilot": "Zalecany następny krok",
        "pilot_text": "Weryfikacja terenowa z podpisanymi dowodami GNSS/zdjęć dla działek oznaczonych „field”, "
                      "oraz ponowna analiza radarowa dla działek „SAR”. Możemy uzgodnić płatny pilotaż dla całego "
                      "zbioru dostawców.",
        "none": "-", "field": "teren", "sar": "SAR",
        "anon": "Identyfikatory działek w tym raporcie zostały spseudonimizowane.",
        "dds_note": "Działki bez uwag można wyeksportować jako plik GeoJSON geolokalizacji gotowy do DDS.",
        "page": "Strona",
    },
    "de": {
        "title": "EUDR-Vorabprüfungsbericht",
        "subtitle": "Prüfung von Lieferantenflächen vor Einreichung der Sorgfaltserklärung (DDS)",
        "disclaimer": "Dieser Bericht ist ein Nachweis zur Unterstützung der Sorgfaltspflicht nach Verordnung (EU) "
                      "2023/1115 (EUDR). Er ist keine Zertifizierung und ersetzt nicht die eigene Sorgfaltserklärung "
                      "des Marktteilnehmers. Die Stichtagsergebnisse stammen aus der konfigurierten Datenquelle "
                      "(siehe Methode); Grenzfälle werden zur Feld- oder Radarprüfung aufgelistet.",
        "batch": "Charge", "generated": "Erstellt", "plots": "Geprüfte Flächen", "rules": "Regelversion",
        "summary": "Zusammenfassung", "pass": "Bestanden", "review": "Prüfen", "fail": "Nicht bestanden",
        "dds_ready": "DDS-bereit (ohne Befund)", "esc_field": "Feldprüfung erforderlich",
        "esc_sar": "Radar-(SAR)-Neuanalyse erforderlich", "exceptions": "Ausnahmeliste", "plot": "Fläche",
        "verdict": "Ergebnis", "findings": "Befunde", "next": "Nächster Schritt", "findings_by_type": "Befunde nach Art",
        "method": "Methode",
        "method_text": "Prüfungen: Geometriegültigkeit und -reparatur, Erkennung von Duplikaten und Überlappungen "
                       "(innerhalb der Charge und zwischen Lieferanten), Polygon-/Punktregel (4 ha), "
                       "Koordinatengenauigkeit (6 Nachkommastellen), Länderplausibilität und vertauschte Koordinaten, "
                       "künstliche Formen (Kreise/Quadrate um einen Mittelpunkt), angegebene vs. berechnete Fläche, "
                       "Pflicht-Metadaten der DDS sowie die Stichtagsprüfung 31.12.2020. Die Ergebnisse sind "
                       "reproduzierbar: Regeln und Parameter werden mit der Charge gespeichert.",
        "pilot": "Empfohlener nächster Schritt",
        "pilot_text": "Feldverifizierung mit signierten GNSS-/Foto-Nachweisen für die als „Feld“ markierten Flächen "
                      "und Radar-Neuanalyse für die als „SAR“ markierten Flächen. Wir können einen bezahlten Piloten "
                      "für den gesamten Lieferantenbestand abstimmen.",
        "none": "-", "field": "Feld", "sar": "SAR",
        "anon": "Flächenkennungen in diesem Bericht sind pseudonymisiert.",
        "dds_note": "Flächen ohne Befund können als DDS-fähiges Geolokalisierungs-GeoJSON exportiert werden.",
        "page": "Seite",
    },
    "es": {
        "title": "Informe de pre-auditoría EUDR",
        "subtitle": "Revisión de parcelas de proveedores antes de presentar la declaración de diligencia debida (DDS)",
        "disclaimer": "Este informe es evidencia de apoyo a la diligencia debida según el Reglamento (UE) 2023/1115 "
                      "(EUDR). No es una certificación y no sustituye la declaración propia del operador. Los "
                      "resultados de la fecha de corte provienen de la fuente de datos configurada (ver Método); "
                      "los casos dudosos se listan para verificación en campo o por radar.",
        "batch": "Lote", "generated": "Generado", "plots": "Parcelas revisadas", "rules": "Versión de reglas",
        "summary": "Resumen", "pass": "Aprobadas", "review": "Revisar", "fail": "No aprobadas",
        "dds_ready": "Listas para DDS (sin hallazgos)", "esc_field": "Requieren verificación en campo",
        "esc_sar": "Requieren reanálisis radar (SAR)", "exceptions": "Lista de excepciones", "plot": "Parcela",
        "verdict": "Resultado", "findings": "Hallazgos", "next": "Siguiente paso",
        "findings_by_type": "Hallazgos por tipo", "method": "Método",
        "method_text": "Controles: validez y reparación de geometría, detección de duplicados y solapes (dentro del "
                       "lote y entre proveedores), regla polígono/punto (4 ha), precisión de coordenadas (6 "
                       "decimales), plausibilidad del país y coordenadas invertidas, formas sintéticas "
                       "(círculos/cuadrados alrededor de un centroide), área declarada vs. calculada, metadatos "
                       "obligatorios de la DDS y control de la fecha de corte 31-12-2020. Los resultados son "
                       "reproducibles: reglas y parámetros se guardan con el lote.",
        "pilot": "Siguiente paso recomendado",
        "pilot_text": "Verificación en campo con evidencia GNSS/foto firmada para las parcelas marcadas 'campo' y "
                      "reanálisis radar para las marcadas 'SAR'. Podemos acordar un piloto de pago para todo el "
                      "conjunto de proveedores.",
        "none": "-", "field": "campo", "sar": "SAR",
        "anon": "Los identificadores de parcela en este informe están seudonimizados.",
        "dds_note": "Las parcelas sin hallazgos pueden exportarse como GeoJSON de geolocalización listo para DDS.",
        "page": "Página",
    },
}

FINDINGS: dict[str, dict[str, str]] = {
    "en": {
        "GEOM_INVALID": "Unusable geometry: {detail}",
        "GEOM_REPAIRED": "Geometry had self-intersections and was repaired ({detail}); confirm with the supplier",
        "FEW_VERTICES": "Only {vertices} vertices: too coarse to be a surveyed boundary",
        "SYNTHETIC_SHAPE": "Perfect {shape}: looks drawn around a centroid, not surveyed on the ground",
        "LOW_PRECISION": "Coordinates have fewer than 6 decimals (EUDR guidance)",
        "TINY_AREA": "Very small polygon ({area_ha} ha)",
        "HUGE_AREA": "Very large polygon ({area_ha} ha); check it is one plot",
        "POINT_TOO_LARGE": "Point given for a plot of {declared_ha} ha; plots of 4 ha or more need a polygon",
        "POINT_NO_AREA": "Point without declared area; cannot confirm the plot is under 4 ha",
        "COUNTRY_MISMATCH": "Location ({lat}, {lon}) is outside {country}",
        "COORD_SWAPPED": "Latitude and longitude look swapped (inside {country} only when swapped)",
        "DUPLICATE": "Duplicate of {other} (overlap {iou:.0%}){x}",
        "OVERLAP_HIGH": "Overlaps {other} by {share:.0%} of the smaller plot{x}",
        "OVERLAP_LOW": "Partly overlaps {other} ({share:.0%} of the smaller plot){x}",
        "MISSING_META": "Missing DDS metadata: {fields}",
        "AREA_MISMATCH": "Declared area {declared_ha} ha vs computed {computed_ha} ha",
        "CUTOFF_RISK": "Cut-off check: {status} (confidence {confidence})",
        "CUTOFF_UNDETERMINED": "Cut-off check inconclusive (confidence {confidence})",
        "_cross": " [different suppliers]",
    },
    "pl": {
        "GEOM_INVALID": "Niepoprawna geometria: {detail}",
        "GEOM_REPAIRED": "Geometria miała samoprzecięcia i została naprawiona ({detail}); potwierdź z dostawcą",
        "FEW_VERTICES": "Tylko {vertices} wierzchołki: zbyt zgrubne, by być granicą pomierzoną w terenie",
        "SYNTHETIC_SHAPE": "Idealny kształt ({shape}): wygląda na narysowany wokół centroidu, nie zmierzony w terenie",
        "LOW_PRECISION": "Współrzędne mają mniej niż 6 miejsc po przecinku (wytyczne EUDR)",
        "TINY_AREA": "Bardzo mały poligon ({area_ha} ha)",
        "HUGE_AREA": "Bardzo duży poligon ({area_ha} ha); sprawdź, czy to jedna działka",
        "POINT_TOO_LARGE": "Punkt podany dla działki {declared_ha} ha; działki od 4 ha wymagają poligonu",
        "POINT_NO_AREA": "Punkt bez deklarowanej powierzchni; nie można potwierdzić, że działka ma poniżej 4 ha",
        "COUNTRY_MISMATCH": "Lokalizacja ({lat}, {lon}) leży poza krajem {country}",
        "COORD_SWAPPED": "Szerokość i długość geograficzna wyglądają na zamienione (w {country} tylko po zamianie)",
        "DUPLICATE": "Duplikat {other} (pokrycie {iou:.0%}){x}",
        "OVERLAP_HIGH": "Nakłada się na {other} w {share:.0%} mniejszej działki{x}",
        "OVERLAP_LOW": "Częściowo nakłada się na {other} ({share:.0%} mniejszej działki){x}",
        "MISSING_META": "Brak metadanych DDS: {fields}",
        "AREA_MISMATCH": "Powierzchnia deklarowana {declared_ha} ha vs obliczona {computed_ha} ha",
        "CUTOFF_RISK": "Kontrola daty granicznej: {status} (pewność {confidence})",
        "CUTOFF_UNDETERMINED": "Kontrola daty granicznej niejednoznaczna (pewność {confidence})",
        "_cross": " [różni dostawcy]",
    },
    "de": {
        "GEOM_INVALID": "Unbrauchbare Geometrie: {detail}",
        "GEOM_REPAIRED": "Geometrie hatte Selbstüberschneidungen und wurde repariert ({detail}); mit Lieferant klären",
        "FEW_VERTICES": "Nur {vertices} Stützpunkte: zu grob für eine vermessene Grenze",
        "SYNTHETIC_SHAPE": "Perfekte Form ({shape}): wirkt um einen Mittelpunkt gezeichnet, nicht vor Ort vermessen",
        "LOW_PRECISION": "Koordinaten haben weniger als 6 Nachkommastellen (EUDR-Leitfaden)",
        "TINY_AREA": "Sehr kleines Polygon ({area_ha} ha)",
        "HUGE_AREA": "Sehr großes Polygon ({area_ha} ha); prüfen, ob es eine einzelne Fläche ist",
        "POINT_TOO_LARGE": "Punkt für eine Fläche von {declared_ha} ha; ab 4 ha ist ein Polygon erforderlich",
        "POINT_NO_AREA": "Punkt ohne Flächenangabe; Fläche unter 4 ha nicht bestätigbar",
        "COUNTRY_MISMATCH": "Standort ({lat}, {lon}) liegt außerhalb von {country}",
        "COORD_SWAPPED": "Breiten- und Längengrad wirken vertauscht (nur vertauscht in {country})",
        "DUPLICATE": "Duplikat von {other} (Überdeckung {iou:.0%}){x}",
        "OVERLAP_HIGH": "Überlappt {other} zu {share:.0%} der kleineren Fläche{x}",
        "OVERLAP_LOW": "Überlappt teilweise {other} ({share:.0%} der kleineren Fläche){x}",
        "MISSING_META": "Fehlende DDS-Metadaten: {fields}",
        "AREA_MISMATCH": "Angegebene Fläche {declared_ha} ha vs. berechnet {computed_ha} ha",
        "CUTOFF_RISK": "Stichtagsprüfung: {status} (Konfidenz {confidence})",
        "CUTOFF_UNDETERMINED": "Stichtagsprüfung nicht eindeutig (Konfidenz {confidence})",
        "_cross": " [verschiedene Lieferanten]",
    },
    "es": {
        "GEOM_INVALID": "Geometría inutilizable: {detail}",
        "GEOM_REPAIRED": "La geometría tenía autointersecciones y se reparó ({detail}); confirmar con el proveedor",
        "FEW_VERTICES": "Solo {vertices} vértices: demasiado grueso para un límite medido en campo",
        "SYNTHETIC_SHAPE": "Forma perfecta ({shape}): parece dibujada alrededor de un centroide, no medida en campo",
        "LOW_PRECISION": "Las coordenadas tienen menos de 6 decimales (guía EUDR)",
        "TINY_AREA": "Polígono muy pequeño ({area_ha} ha)",
        "HUGE_AREA": "Polígono muy grande ({area_ha} ha); verificar que sea una sola parcela",
        "POINT_TOO_LARGE": "Punto para una parcela de {declared_ha} ha; desde 4 ha se exige polígono",
        "POINT_NO_AREA": "Punto sin área declarada; no se puede confirmar que sea menor de 4 ha",
        "COUNTRY_MISMATCH": "La ubicación ({lat}, {lon}) está fuera de {country}",
        "COORD_SWAPPED": "Latitud y longitud parecen invertidas (solo dentro de {country} al invertirlas)",
        "DUPLICATE": "Duplicado de {other} (solape {iou:.0%}){x}",
        "OVERLAP_HIGH": "Se solapa con {other} en {share:.0%} de la parcela menor{x}",
        "OVERLAP_LOW": "Se solapa parcialmente con {other} ({share:.0%} de la parcela menor){x}",
        "MISSING_META": "Faltan metadatos de la DDS: {fields}",
        "AREA_MISMATCH": "Área declarada {declared_ha} ha vs calculada {computed_ha} ha",
        "CUTOFF_RISK": "Control de fecha de corte: {status} (confianza {confidence})",
        "CUTOFF_UNDETERMINED": "Control de fecha de corte no concluyente (confianza {confidence})",
        "_cross": " [proveedores distintos]",
    },
}

NEXT_STEP = {
    "en": {"pass": "Ready for DDS", "review": "Ask supplier to correct / confirm", "fail": "Resolve before DDS filing",
           "field": "Field verification", "sar": "Radar re-analysis"},
    "pl": {"pass": "Gotowe do DDS", "review": "Poproś dostawcę o poprawkę / potwierdzenie",
           "fail": "Rozwiąż przed złożeniem DDS", "field": "Weryfikacja terenowa", "sar": "Analiza radarowa"},
    "de": {"pass": "DDS-bereit", "review": "Lieferant um Korrektur / Bestätigung bitten",
           "fail": "Vor DDS-Einreichung klären", "field": "Feldverifizierung", "sar": "Radar-Neuanalyse"},
    "es": {"pass": "Lista para DDS", "review": "Pedir corrección / confirmación al proveedor",
           "fail": "Resolver antes de presentar la DDS", "field": "Verificación en campo", "sar": "Reanálisis radar"},
}


def lang_of(code: str | None) -> str:
    return code if code in LANGS else "en"


def render_finding(f: dict[str, Any], lang: str, ref_map: dict[str, str] | None = None) -> str:
    lang = lang_of(lang)
    tpl = FINDINGS[lang].get(f["code"]) or FINDINGS["en"].get(f["code"], f["code"])
    p = dict(f.get("params") or {})
    if ref_map and "other" in p:
        p["other"] = ref_map.get(p["other"], p["other"])
    p["x"] = FINDINGS[lang]["_cross"] if p.get("cross_supplier") else ""
    if "fields" in p and isinstance(p["fields"], list):
        p["fields"] = ", ".join(p["fields"])
    try:
        return tpl.format(**p)
    except (KeyError, ValueError, IndexError):
        return f["code"]
