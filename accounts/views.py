from django.contrib.auth import login
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.urls import reverse

from dashboard.forms import CustomerRegistrationForm


def role_select(request):
    return render(request, 'accounts/role_select.html')


class RoleLoginView(LoginView):
    template_name = 'accounts/login.html'

    def form_valid(self, form):
        user = form.get_user()
        selected_role = (
            self.request.POST.get('role')
            or self.request.GET.get('role', 'customer')
        )

        # 1. Superuser card -> is_superuser only
        if selected_role == 'superuser' and not user.is_superuser:
            form.add_error(None, "This account does not have Superuser access.")
            return self.form_invalid(form)

        # 2. Staff card -> is_staff only (superuser also allowed)
        if selected_role == 'staff' and not user.is_staff:
            form.add_error(None, "This account does not have Staff access.")
            return self.form_invalid(form)

        # 3. Customer card -> normal users only
        if selected_role == 'customer' and (user.is_staff or user.is_superuser):
            form.add_error(None, "Please use the Staff or Superuser login page.")
            return self.form_invalid(form)

        return super().form_valid(form)

    def get_success_url(self):
        user = self.request.user
        if user.is_superuser or user.is_staff:
            return reverse('home')
        return reverse('customer_tickets')


def register(request):
    if request.method == 'POST':
        form = CustomerRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.is_staff = False
            user.is_superuser = False
            user.save()
            login(request, user)
            return redirect('customer_tickets')
    else:
        form = CustomerRegistrationForm()

    return render(request, 'accounts/register.html', {'form': form, 'role': 'customer'})