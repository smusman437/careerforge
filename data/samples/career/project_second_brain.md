---
title: "Project - Second Brain Agent"
doc_type: project
---
# Second Brain Agent (2025)

An agentic RAG assistant that answers questions from personal documents and falls back to web search when the documents are not enough.

## Problem and approach
I wanted a private assistant that answers from my own notes without making things up. I built a LangGraph workflow with a planner, a retriever, a generator, and a verifier that checks every answer against the retrieved context.

## What I built
- An ingestion pipeline: PDF and Markdown loading, overlap chunking, and embeddings stored in ChromaDB.
- A planner node that routes each question to documents, web search, both, or a direct answer.
- A verifier node that checks each answer against the context and retries up to 2 times.
- A FastAPI backend and a Streamlit chat UI with conversation memory.
- An evaluation harness with 8 test questions that reached 87% accuracy, used to compare chunk sizes of 800 and 1200 characters.

## Tools
Python, LangGraph, OpenAI API, ChromaDB, FastAPI, Streamlit, pytest.

## Result
Answer accuracy on the evaluation set improved from 62% with plain RAG to 87% after adding the verifier and query rewriting.
