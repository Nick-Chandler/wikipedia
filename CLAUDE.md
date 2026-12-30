# Wikipedia Semantic Search

A Go-based search engine that lets users describe a topic in plain English, find relevant English Wikipedia articles, and read them in the app.

## Ingestion

The ingestion pipeline runs locally on an RTX 5050 laptop. It reads decompressed Wikipedia XML, cleans the Wikitext, and generates one embedding per paragraph using the proposed BGE Small model. Paragraphs that exceed the 512-token input limit are skipped. Embeddings and article metadata are stored in a vector database.

## Search

The web frontend sends queries to a Go REST API. The API uses the same embedding model on CPU, searches for similar paragraphs, and returns ranked articles. The app fetches article HTML from Wikipedia when a user opens a result.

The deployed app will cover a subset of popular articles and run on AWS with a monthly budget of $20–$30.
