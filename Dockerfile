FROM python3.12

RUN pip install -r requirements-freeze.txt

COPY src src

CMD python src/main.py