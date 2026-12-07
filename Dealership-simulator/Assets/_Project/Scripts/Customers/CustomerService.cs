using System.Collections.Generic;
using UnityEngine;
using PineRidge.Core;

namespace PineRidge.Customers
{
    public class CustomerService : MonoBehaviour
    {
        public static CustomerService Instance { get; private set; }

        private readonly List<CustomerInstance> activeCustomers = new List<CustomerInstance>();
        public IReadOnlyList<CustomerInstance> ActiveCustomers => activeCustomers;

        private void Awake()
        {
            if (Instance != null) { Destroy(gameObject); return; }
            Instance = this;
            DontDestroyOnLoad(gameObject);
        }

        public CustomerInstance SpawnCustomer(string archetype, string name)
        {
            var c = new CustomerInstance
            {
                customerId = "CUST-" + (activeCustomers.Count + 1).ToString("D3"),
                displayName = name,
                archetype = archetype,
                state = CustomerJourneyState.Arrived,
                mood = CustomerMood.Excited
            };
            activeCustomers.Add(c);
            GameEvents.PublishCustomerArrived(c);
            GameEvents.PublishNotify(name + " arrived at the dealership!");
            return c;
        }

        public void AdvanceState(CustomerInstance c, CustomerJourneyState newState)
        {
            c.state = newState;
        }
    }
}