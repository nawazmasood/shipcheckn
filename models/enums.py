from enum import Enum


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class Category(str, Enum):
    MOBILE_UX = "mobile_ux"
    PERFORMANCE = "performance"
    ACCESSIBILITY = "accessibility"
    SECURITY_LINKS = "security_links"
    SEO_CONTENT = "seo_content"


CATEGORY_LABELS = {
    Category.MOBILE_UX: "Mobile UX",
    Category.PERFORMANCE: "Performance",
    Category.ACCESSIBILITY: "Accessibility",
    Category.SECURITY_LINKS: "Security & Links",
    Category.SEO_CONTENT: "SEO & Content",
}

SEVERITY_ORDER = [Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW, Severity.INFO]
