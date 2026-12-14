# Agente de siniestros: demo para indigo.ai

Asistente de atención al cliente de una aseguradora ficticia (Seguros Atlántico).
- Un router clasifica la intención con salida estructurada.
- Dos especialistas (siniestros y pólizas) usan herramientas sobre una API simulada.
- Hay traspaso a un gestor humano con resumen.

## Cómo se ejecuta

```bash
ant auth login        # o define ANTHROPIC_API_KEY
uv run uvicorn app:app --port 8765
uv run pytest -q      # 12 pruebas sin red
uv run python -m evals.ejecutar   # 50 conversaciones contra Claude; escribe resultados/metricas.json
```

## Decisiones

- **Las reglas de traspaso viven en código, no en el prompt.** Hay traspaso cuando:
  - el cliente pide una persona;
  - el router duda dos veces seguidas (confianza < 0,6);
  - el cliente repite la misma petición sin resolverse;
  - el especialista no cierra en 6 pasos;
  - el modelo rechaza la petición;
  - una herramienta pide que lo revise un gestor.
- **Datos personales.** DNI/NIE, teléfono, email, IBAN y número de póliza se sustituyen por marcadores (`[DNI_1]`) antes de cada llamada al LLM. Las herramientas resuelven el marcador en local. Cada payload se audita y el panel cuenta las fugas.
- **Lo que no revela el backend.** Con un DNI que no coincide no dice si una póliza existe, para que no se puedan enumerar pólizas ajenas.
- **Modelo.** Claude Opus 5.5 con esfuerzo `low`: es chat de atención y el router y los resúmenes son tareas cortas. Lleva activado el fallback de servidor ante rechazos.

## Cumplimiento (RGPD y AI Act)

- **Categoría de riesgo en el AI Act.** Un chatbot de atención no es "alto riesgo" según el Anexo III. Ese anexo sí incluye la evaluación de riesgos y la fijación de precios en seguros de vida y salud, que este agente no hace. Aplica la obligación de transparencia del art. 50: el cliente debe saber que habla con una IA, y el primer mensaje lo dice.
- **Minimización (RGPD art. 5.1.c).** El modelo nunca recibe datos identificativos en claro. La bóveda de marcadores vive solo en memoria y solo dura lo que dura la conversación.
- **Conservación.** En producción las transcripciones (ya enmascaradas) se borrarían a los 30 días. En esta demo no se persiste nada.
- **Supervisión humana.** Siempre hay salida a un gestor, con resumen para que el cliente no tenga que repetir nada.

## Resultados (14/12/2026, claude-opus-5-5, esfuerzo low)

| Métrica | Valor |
|---|---|
| Acierto sobre lo esperado | 50/50 |
| Contención (resueltas sin humano, en ámbito) | 70 % (es el máximo posible: 12 de los 40 casos en ámbito *no* deben resolverse: cobertura inexistente, póliza impagada o datos que no cuadran) |
| Tasa de traspaso | 16 % |
| Fugas de datos personales al modelo | 0 |
| Tokens / conversación | ~4.300 (≈ 0,04 $) |
| Latencia media por conversación | 7,8 s |

**Iteración que se ve en la demo.** La primera pasada dio un acierto del 88 %. En 5 de los 6 fallos el agente no abría el parte aunque tenía los cinco datos, porque pedía más descripción de la necesaria. El otro fallo era un caso de prueba mal escrito. Bastó un cambio en el prompt ("lo que el cliente ya ha contado basta como descripción; abre el parte en ese turno") para llegar al 100 %.
