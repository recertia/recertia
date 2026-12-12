def last_included(items):
    # Bug: range excludes the final index
    return [items[i] for i in range(len(items) - 1)]
