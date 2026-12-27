ROWS = [("service-a", 12, 0.4), ("service-b", 7, 1.25), ("service-c", 131, 0.03)]


def render(rows):
    return "\n".join(f"{name} {count} {rate}" for name, count, rate in rows)


if __name__ == "__main__":
    print(render(ROWS))
