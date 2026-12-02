---
title: "Projects - ShopSense and UrduSentiment"
doc_type: project
---
# ShopSense (2024)

A sales analytics dashboard for small retail shops built with Django and PostgreSQL.

- Designed a PostgreSQL schema for products, sales, and customers, with monthly summary tables.
- Built REST endpoints with Django REST Framework, consumed by a basic React frontend.
- Added role-based access for shop owners and cashiers.
- Result: 12 shops used it daily for stock alerts and best-seller reports.

Tools: Django, Django REST Framework, PostgreSQL, React (basic), Docker.

# UrduSentiment (2023)

A Roman Urdu sentiment classifier for product reviews and tweets.

- Collected and labeled 2,000 Roman Urdu tweets.
- Trained a TF-IDF and logistic regression model with scikit-learn and reached 84% accuracy on a held-out test set.
- Exposed the model through a small FastAPI endpoint.

Tools: Python, scikit-learn, pandas, FastAPI.
