def train_core(x, y):
    from sklearn.linear_model import Ridge
    return Ridge(alpha=2.1).fit(x, y)

def model_value(model, x, ref):
    return model.predict(x)[0]
