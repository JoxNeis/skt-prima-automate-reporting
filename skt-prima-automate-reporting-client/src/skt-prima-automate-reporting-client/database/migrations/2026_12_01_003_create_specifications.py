# models/Specification.py
from config import CALCULATED_DECIMAL_DIGIT


def up(connection):
    """Create `specifications` (per-brand targets/tolerances/anomaly tolerances with validity range) + brand_id index."""
    connection.execute(f"""
        CREATE TABLE specifications (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            brand_id         INTEGER NOT NULL REFERENCES brands (id),
            mouth_end        REAL    NOT NULL,
            burn_end         REAL    NOT NULL,
            cigarette_weight REAL    NOT NULL,
            mouth_end_tolerance        REAL NOT NULL DEFAULT 0 CHECK (mouth_end_tolerance >= 0),
            burn_end_tolerance         REAL NOT NULL DEFAULT 0 CHECK (burn_end_tolerance >= 0),
            cigarette_weight_tolerance REAL NOT NULL DEFAULT 0 CHECK (cigarette_weight_tolerance >= 0),
            mouth_end_anomaly_tolerance        REAL CHECK (mouth_end_anomaly_tolerance IS NULL OR mouth_end_anomaly_tolerance >= 0),
            burn_end_anomaly_tolerance         REAL CHECK (burn_end_anomaly_tolerance IS NULL OR burn_end_anomaly_tolerance >= 0),
            cigarette_weight_anomaly_tolerance REAL CHECK (cigarette_weight_anomaly_tolerance IS NULL OR cigarette_weight_anomaly_tolerance >= 0),
            valid_from       TEXT    NOT NULL,
            valid_until      TEXT,
            CHECK (mouth_end = ROUND(mouth_end, {CALCULATED_DECIMAL_DIGIT})),
            CHECK (burn_end = ROUND(burn_end, {CALCULATED_DECIMAL_DIGIT})),
            CHECK (cigarette_weight = ROUND(cigarette_weight, {CALCULATED_DECIMAL_DIGIT})),
            CHECK (mouth_end_tolerance = ROUND(mouth_end_tolerance, {CALCULATED_DECIMAL_DIGIT})),
            CHECK (burn_end_tolerance = ROUND(burn_end_tolerance, {CALCULATED_DECIMAL_DIGIT})),
            CHECK (cigarette_weight_tolerance = ROUND(cigarette_weight_tolerance, {CALCULATED_DECIMAL_DIGIT})),
            CHECK (mouth_end_anomaly_tolerance = ROUND(mouth_end_anomaly_tolerance, {CALCULATED_DECIMAL_DIGIT})),
            CHECK (burn_end_anomaly_tolerance = ROUND(burn_end_anomaly_tolerance, {CALCULATED_DECIMAL_DIGIT})),
            CHECK (cigarette_weight_anomaly_tolerance = ROUND(cigarette_weight_anomaly_tolerance, {CALCULATED_DECIMAL_DIGIT})),
            CHECK (valid_until IS NULL OR valid_until >= valid_from)
        )
    """)
    connection.execute("CREATE INDEX idx_specifications_brand_id ON specifications (brand_id)")
