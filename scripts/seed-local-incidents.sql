INSERT INTO services
    (id, name, environment, repo_owner, repo_name, allowed_branch, workflow_id, health_target_id)
VALUES
    ('51e2d9f4-6c05-4464-af11-f99e4500a33a', 'checkout-demo', 'sandbox',
     'local', 'checkout', 'main', 'disabled', 'checkout-demo'),
    ('c45b1960-274c-4a49-b003-ee4e3104a3d7', 'checkout-demo-fault', 'sandbox',
     'local', 'checkout', 'main', 'disabled', 'checkout-demo-fault')
ON CONFLICT (name, environment) DO NOTHING;
