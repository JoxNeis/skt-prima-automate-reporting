"""SQL for the reference data a report is calculated with: groups (+ brand, subbrand),
specifications and non-conformities."""
import sqlite3

from models.Brand import Brand
from models.Category import Category
from models.Group import Group
from models.NonConformity import NonConformity
from models.Specification import Specification
from models.Subbrand import Subbrand
from utils.date_utils import parse_date


def list_groups(connection: sqlite3.Connection) -> list:
    """All groups with their brand and subbrand (brand.specification left None)."""
    rows = connection.execute("""
        SELECT g.*, b.name AS brand_name, b.code AS brand_code,
               s.name AS subbrand_name, s.code AS subbrand_code, s.cigarette_amount,
               s.brand_id AS subbrand_brand_id, sb.name AS subbrand_brand_name, sb.code AS subbrand_brand_code
        FROM groups AS g
        JOIN brands AS b ON b.id = g.brand_id
        LEFT JOIN subbrands AS s ON s.id = g.subbrand_id
        LEFT JOIN brands AS sb ON sb.id = s.brand_id
        ORDER BY g.id
    """)
    groups = []
    for row in rows:
        subbrand = None
        if row["subbrand_id"] is not None:
            subbrand = Subbrand(
                id=row["subbrand_id"], name=row["subbrand_name"], code=row["subbrand_code"],
                cigarette_amount=row["cigarette_amount"],
                brand=Brand(id=row["subbrand_brand_id"], name=row["subbrand_brand_name"],
                            code=row["subbrand_brand_code"]),
            )
        try:
            group = Group(
                group_id=row["id"],
                group_name=row["group_name"],
                group_code=row["group_code"],
                group_plant=row["group_plant"],
                group_building=row["group_building"],
                group_number=row["group_number"],
                brand=Brand(id=row["brand_id"], name=row["brand_name"], code=row["brand_code"]),
                subbrand=subbrand,
            )
        except ValueError as error:
            raise ValueError(
                f"Group {row['group_name']!r}: its subbrand {row['subbrand_code']!r} belongs to another brand "
                f"than the group's brand {row['brand_code']!r}. Fix it on the settings page."
            ) from error
        groups.append(group)
    return groups


def list_specifications(connection: sqlite3.Connection) -> dict:
    """{brand_id: [Specification, ...]}, newest valid_from first."""
    by_brand: dict = {}
    for row in connection.execute("SELECT * FROM specifications ORDER BY valid_from DESC, id DESC"):
        by_brand.setdefault(row["brand_id"], []).append(Specification(
            id=row["id"],
            mouth_end=row["mouth_end"],
            burn_end=row["burn_end"],
            cigarette_weight=row["cigarette_weight"],
            mouth_end_tolerance=row["mouth_end_tolerance"],
            burn_end_tolerance=row["burn_end_tolerance"],
            cigarette_weight_tolerance=row["cigarette_weight_tolerance"],
            mouth_end_anomaly_tolerance=row["mouth_end_anomaly_tolerance"],
            burn_end_anomaly_tolerance=row["burn_end_anomaly_tolerance"],
            cigarette_weight_anomaly_tolerance=row["cigarette_weight_anomaly_tolerance"],
            valid_from=parse_date(row["valid_from"]),
            valid_until=parse_date(row["valid_until"]),
        ))
    return by_brand


def list_non_conformities(connection: sqlite3.Connection) -> list:
    """All non-conformities with their category, by id."""
    rows = connection.execute("""
        SELECT n.*, c.code AS category_code, c.name AS category_name, c.multiplier
        FROM non_conformities AS n JOIN categories AS c ON c.id = n.category_id
        ORDER BY n.id
    """)
    return [
        NonConformity(
            id=row["id"],
            name=row["name"],
            code=row["code"],
            severity_point=row["severity_point"],
            view_column=row["view_column"],
            category=Category(id=row["category_id"], code=row["category_code"],
                              name=row["category_name"], multiplier=row["multiplier"]),
            valid_from=parse_date(row["valid_from"]),
            valid_until=parse_date(row["valid_until"]),
        )
        for row in rows
    ]
