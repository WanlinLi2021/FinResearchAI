FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AWS_EC2_METADATA_DISABLED=true HOME=/nonexistent
RUN pip install --no-cache-dir "boto3>=1.36,<2" "mcp>=1.12,<2" "langchain-openai>=1,<2" "langgraph>=1,<2" "python-dotenv>=1,<2"
COPY . .
RUN touch agents/__init__.py mcp_clients/__init__.py isolated/__init__.py && python scripts/init_database.py && echo '[]' > data/research_documents.json && chmod -R a+rX /app
USER 10001:10001
RUN python -c "import agents.run_agent, agents.research_store"
ENTRYPOINT ["python","-m","isolated.runtime"]
