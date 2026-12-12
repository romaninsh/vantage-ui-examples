# Dinner orders

Companies order dinner in plain words. A model reads each message against
tonight's menu, and the order is placed or handed to a person with the reason.

## Run it

```sh
./ingress.sh
(cd web/kitchen && npm install && npm run build)
```

Put an OpenRouter key in `.env.local` as `SECRET_AI_KEY=...`, then open the
folder in Vantage. **User UI** in the title bar opens the web pages:

- `/` places an order, typed or written by the model.
- `/desk` is the kitchen: waiting, needs a person, placed, stock.

The desktop pages are the back office: every request, dead letters with
**Send back**, the menu with **Hustle the cook**, and **Generate orders**.

## Where things are

- `provider/classifier.yaml`, `provider/writer.yaml`: the models.
- `workflow/classify_orders.yaml`: one run per waiting request.
- `action/classify_order.yaml`: `ai("classifier").complete(...)`, then `place_order`, or `reject`.
- `table/queue_*.yaml`: the queues, each a rule over `request` or `request_dead`.
