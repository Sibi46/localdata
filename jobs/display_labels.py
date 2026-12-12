"""Presentation labels; stored account names and authorization roles stay intact."""
def member_name(user):
    if not user:
        return ''
    if getattr(user, 'admin_role', '') == 'super_admin':
        return 'LocalFrom Admin'
    return user.get_full_name() or user.username


def chat_name(user):
    if getattr(user, 'admin_role', '') == 'super_admin':
        return 'LocalFrom Admin'
    company = getattr(user, 'company', None)
    return getattr(company, 'company_name', '') or member_name(user)


def role_name(user):
    return 'LocalFrom Admin' if getattr(user, 'admin_role', '') == 'super_admin' else user.get_admin_role_display()
